"""OCR service for receipt text extraction.

Routes between pdfplumber (digital PDFs) and MinerU (photo receipts). When MinerU cannot be
reached, ``OCRUnavailableError`` lets the pipeline read the image with a vision model instead.
A GPU queue that is busy or refuses (GQ1) is not that: it raises its own error, so a receipt is
never read less well because of the queue.
"""

import asyncio
import mimetypes
from io import BytesIO
from pathlib import Path

import httpx
import pdfplumber
from PIL import Image, ImageOps, UnidentifiedImageError

from app.core.config import settings
from app.core.logging import get_logger
from app.services import gpuqueue

logger = get_logger(__name__)

IMAGE_SUFFIXES = {".jpg", ".jpeg", ".png", ".webp"}

# Booked for one receipt's OCR: a rendered receipt took 20.6 s (docs/vLLM_MANUAL_TEST.md)
OCR_SECONDS = 30

# A photo Telegram compressed (it caps the long side at 1280) leaves a receipt ~290 px
# wide, and MinerU then invents words instead of reading them: the deployed Lidl photo
# came back as "Lid1 Suont Ky Esooo-Harakallto". Enlarging that same image 3x turned it
# back into readable product lines and prices. Beyond 3x there is no detail to recover.
MAX_UPSCALE_FACTOR = 3
# Below this the enlargement is not worth a re-encode: a 1 px difference must not
# quadruple MinerU's work the way the old ceil() did (999 px -> 1998 px).
MIN_UPSCALE_FACTOR = 1.25
# Upper bound on the enlarged image; beyond this the resize costs more memory than the
# detail it could recover is worth (no compose service sets a memory limit). A backstop,
# not the usual gate: with the default thresholds the result stays under ~8 MP; a long
# stitched screenshot (700 x 30000) is what it exists for.
MAX_UPSCALED_PIXELS = 40_000_000
UPSCALE_JPEG_QUALITY = 95


class OCRUnavailableError(Exception):
    """The OCR service could not be reached, timed out, or failed on its side (5xx)."""


def is_pdf(file_path: str | Path) -> bool:
    return Path(file_path).suffix.lower() == ".pdf"


def content_type_for(file_path: str | Path) -> str:
    """MIME type from the file name, e.g. image/png; octet-stream when unknown.

    The stored name's suffix comes from the validated upload content type
    (receipt_ingest.SUFFIX_FOR_CONTENT_TYPE), so this round-trips.
    """
    guessed, _ = mimetypes.guess_type(str(file_path))
    return guessed or "application/octet-stream"


async def needs_mineru(file_path: str | Path) -> bool:
    """Whether reading this file reaches MinerU: every image, and a PDF with no text layer.

    The same routing as `extract_text_from_receipt`, asked before there is a lease (GQ1). A
    PDF that cannot be opened answers no: reading it fails before MinerU is called.
    """
    path = Path(file_path)
    if not is_pdf(path):
        return path.suffix.lower() in IMAGE_SUFFIXES
    try:
        return not (await asyncio.to_thread(_extract_from_pdf, path)).strip()
    except Exception:  # noqa: BLE001 - already logged; the read reports it on the receipt
        return False


async def extract_text_from_receipt(file_path: str) -> str:
    """Extract text from receipt image or PDF.

    Routes:
    - PDF files → pdfplumber, then MinerU when the PDF has no text layer
    - Image files → MinerU OCR service (for photo receipts)

    A scanned or photographed receipt saved as a PDF has no text layer, so
    pdfplumber returns "". That used to be handed straight to the model, which
    read nothing, and the receipt completed with zero lines (H07). MinerU's
    /file_parse accepts PDFs, so it is the same OCR call the image path makes.

    Raises:
        ValueError: If file type unsupported.
        OCRUnavailableError: If MinerU cannot be reached or fails on its side.
        httpx.HTTPError: For other MinerU request failures.
    """
    path = Path(file_path)

    if is_pdf(path):
        logger.info("Extracting text from PDF", extra={"file": path.name})
        text = await asyncio.to_thread(_extract_from_pdf, path)
        if text.strip():
            return text
        logger.info(
            "PDF has no text layer, sending it to MinerU", extra={"file": path.name}
        )
        return await _extract_from_image(path)
    if path.suffix.lower() in IMAGE_SUFFIXES:
        logger.info("Extracting text from image via MinerU", extra={"file": path.name})
        return await _extract_from_image(path)
    raise ValueError(f"Unsupported file type: {path.suffix}")


def _extract_from_pdf(pdf_path: Path) -> str:
    """Extract text from PDF using pdfplumber (blocking; run it in a thread)."""
    try:
        with pdfplumber.open(pdf_path) as pdf:
            pages_text = [page.extract_text() or "" for page in pdf.pages]
            text = "\n".join(pages_text)
            logger.debug(f"Extracted {len(text)} chars from {len(pdf.pages)} pages")
            return text
    except Exception as e:
        logger.error(f"PDF extraction failed for {pdf_path}: {e}")
        raise


def prepare_image_upload(image_path: str | Path) -> tuple[str, bytes, str]:
    """What to send MinerU: ``(name, bytes, content type)``, enlarged when it is narrow.

    A cropped or compressed receipt can arrive a few hundred pixels wide - the deployed
    Lidl photo was 289x1280 - and MinerU then invents words instead of reading them. The
    gate is the image's own shorter side, so a full iPad frame (1500x2000) is left alone
    while a crop of the same receipt is enlarged. Any decode, resize or encode failure (a
    test double, a format Pillow does not know, a decompression bomb, an out-of-memory
    resize or JPEG encode) sends the original bytes untouched: OCR quality must never be
    able to fail a receipt.
    """
    image_path = Path(image_path)
    raw = image_path.read_bytes()
    content_type = content_type_for(image_path)
    minimum_width = settings.MINERU_UPSCALE_BELOW_WIDTH
    if minimum_width <= 0:
        return image_path.name, raw, content_type

    try:
        with Image.open(BytesIO(raw)) as stored:
            # Size first, transpose after: the short and long sides do not change under a
            # rotation, and `exif_transpose` decodes the whole image - a 90 MP photo that
            # is not going to be enlarged must not be decoded at all.
            width, height = stored.size
            shortest = min(width, height)
            if shortest >= minimum_width:
                return image_path.name, raw, content_type
            factor = min(MAX_UPSCALE_FACTOR, minimum_width / shortest)
            if factor < MIN_UPSCALE_FACTOR:
                return image_path.name, raw, content_type
            if width * height * factor * factor > MAX_UPSCALED_PIXELS:
                logger.info(
                    "skipped enlarging an oversized receipt image",
                    extra={"file": image_path.name, "size": [width, height]},
                )
                return image_path.name, raw, content_type
            # Only now decode, and bake the EXIF rotation into the pixels we send.
            image = ImageOps.exif_transpose(stored)
            width, height = image.size
            if image.mode.startswith("I") or image.mode == "F":
                # convert("RGB") clips 16-bit samples rather than scaling them, turning a
                # 16-bit scan into a blank white page. Keep it grey instead.
                image = image.convert("I").point(lambda value: value / 256).convert("L")
            if image.mode in ("RGBA", "LA", "PA") or (
                image.mode == "P" and "transparency" in image.info
            ):
                # Flatten onto white: a transparent page exported with black pixels under
                # the alpha would otherwise reach OCR as an all-black receipt.
                rgba = image.convert("RGBA")
                white = Image.new("RGB", rgba.size, "white")
                white.paste(rgba, mask=rgba.getchannel("A"))
                image = white
            enlarged = image.convert("RGB").resize(
                (round(width * factor), round(height * factor)),
                Image.Resampling.LANCZOS,
            )
            buffer = BytesIO()
            enlarged.save(buffer, format="JPEG", quality=UPSCALE_JPEG_QUALITY)
    except (
        UnidentifiedImageError,
        OSError,
        ValueError,
        Image.DecompressionBombError,
        MemoryError,
    ):
        logger.debug(
            "could not decode the image for enlargement",
            extra={"file": image_path.name},
        )
        return image_path.name, raw, content_type

    logger.info(
        "enlarged a small receipt image for OCR",
        extra={
            "file": image_path.name,
            "was": [width, height],
            "now": [round(width * factor), round(height * factor)],
        },
    )
    # The bytes are JPEG now, so the part's name must say so: MinerU (and anything else
    # dispatching on the suffix) must not be handed a .png that is a JPEG.
    return image_path.with_suffix(".jpg").name, buffer.getvalue(), "image/jpeg"


async def prepared_image_upload(image_path: str | Path) -> tuple[str, bytes, str]:
    """`prepare_image_upload` off the event loop; the decode/resize/encode blocks."""
    return await asyncio.to_thread(prepare_image_upload, image_path)


async def _extract_from_image(image_path: Path) -> str:
    """Extract text from an image with the self-hosted MinerU FastAPI endpoint.

    Returns:
        Extracted markdown text ("" when MinerU finds nothing).

    Raises:
        OCRUnavailableError: Connection failure, timeout, or a 5xx response.
        httpx.HTTPError: Other request failures (4xx).
        gpuqueue.GpuQueueError: no GPU in time, or the claim was refused (queue on).
    """
    url = f"{settings.MINERU_BASE_URL}/file_parse"

    form_data = {
        "backend": "pipeline",  # OCR pipeline (not VLM)
        "lang_list": settings.MINERU_LANG,
        "formula_enable": str(settings.MINERU_ENABLE_FORMULA).lower(),
        "table_enable": str(settings.MINERU_ENABLE_TABLE).lower(),
        "return_md": "true",
        "return_content_list": "false",
        "return_model_output": "false",
        "return_middle_json": "false",
        "return_images": "false",
        "response_format_zip": "false",
        "start_page_id": "0",
        "end_page_id": "99999",
    }

    name, data, upload_content_type = await prepared_image_upload(image_path)

    claim = settings.GPUQUEUE_MINERU_CLAIM
    try:
        async with (
            gpuqueue.lease([claim], est=OCR_SECONDS, note="receipt OCR") as lease,
            httpx.AsyncClient(
                timeout=settings.MINERU_TIMEOUT + lease.take_load_seconds(claim)
            ) as client,
        ):
            files = {"files": (name, data, upload_content_type)}
            logger.debug(f"Sending {image_path.name} to MinerU at {url}")
            response = await client.post(url, data=form_data, files=files)
            response.raise_for_status()

            json_resp = response.json()
    except (httpx.ConnectError, httpx.TimeoutException) as e:
        logger.warning("MinerU unreachable", extra={"error": repr(e)})
        raise OCRUnavailableError(f"MinerU unreachable: {e!r}") from e
    except httpx.HTTPStatusError as e:
        if (
            gpuqueue.enabled()
            and e.response.status_code == 503
            and "Retry-After" in e.response.headers
        ):
            # Busy, not broken: no reason to read the image without OCR
            raise gpuqueue.GpuBusy("The OCR service is busy. Try again later") from e
        if e.response.status_code >= 500:
            logger.warning(
                "MinerU server error", extra={"status": e.response.status_code}
            )
            raise OCRUnavailableError(
                f"MinerU returned {e.response.status_code}"
            ) from e
        logger.error(f"MinerU API request failed for {image_path}: {e}")
        raise
    except httpx.HTTPError as e:
        logger.error(f"MinerU API request failed for {image_path}: {e}")
        raise

    # Response structure: {"results": {"<filename>": {"md_content": "..."}}}
    results = json_resp.get("results", {})
    if not results:
        logger.warning("MinerU returned empty results")
        return ""

    doc_data = results[next(iter(results))]
    markdown_text = str(doc_data.get("md_content") or "")
    logger.info(f"Extracted {len(markdown_text)} chars from MinerU OCR")
    return markdown_text
