/**
 * English message catalogue (Post-MVP frontier item 13, phase 2): the source of every key.
 * `fi.ts` is typed against this file (`Messages = typeof en`), so a key missing there - or
 * typed differently, e.g. a plain string where this has a plural pair - fails `tsc`.
 *
 * English is also the runtime fallback (`lib/i18n/index.ts`'s `t()`): any key a language's
 * catalogue does not resolve to a string falls back to this file's value, same as a product's
 * own `display_names` falling back to its canonical name.
 *
 * Out of scope this phase (unchanged, still English only): the products screen, the receipt
 * screens, `/scan`, `/area`, the scanner components, `components-demo` and `fridge-mocks` -
 * none of their text runs through this catalogue yet.
 */

export const en = {
  shell: {
    nav: {
      main: 'Main',
      stock: 'Stock',
      shopping: 'Shopping',
      receipts: 'Receipts',
      products: 'Products',
      gone: 'Gone',
      more: 'More',
      settings: 'Settings',
    },
  },
  status: {
    retry: 'Retry',
    retryLabel: 'Retry {label}',
    failed: '{label} failed',
    dismiss: 'Dismiss',
    dismissLabel: 'Dismiss {label}',
    more: 'and {count} more',
    unreachable: 'Not reaching the kitchen server',
    showingFrom: ' · showing stock from {when}',
    tryAgain: 'Try again',
    lastUpdated: 'Last updated {when}',
    // What a failed mutation calls itself (`meta.label`, `hooks/useFailedActions.ts`); reads
    // in front of `failed`
    action: {
      unnamed: 'An action',
      add: 'Add',
      quickAdd: 'Quick add',
      save: 'Save',
      clear: 'Clear',
      consume: 'Consume',
      bringBack: 'Bring back',
      delete: 'Delete',
      undo: 'Undo',
      bought: 'Bought',
      remove: 'Remove',
      clearBought: 'Clear bought',
      generate: 'Generate',
    },
  },
  common: {
    close: 'Close',
    tryAgain: 'Try again',
    keepMine: 'Keep mine',
    useTheirs: 'Use {value}',
    fieldChangedWhileOpen: '{label} changed to {value} while this was open',
    cancel: 'Cancel',
    add: 'Add',
    back: 'Back',
    save: 'Save',
    delete: 'Delete',
    location: 'Location',
    expiry: 'Expiry',
    category: 'Category',
  },
  notFound: {
    title: 'This page could not be found.',
    back: 'Back to the fridge',
  },
  errorScreen: {
    title: 'Something went wrong',
    body:
      'Kyokki hit an error it could not recover from on its own. It is trying again by ' +
      'itself, so you can leave this screen alone.',
    retry: 'Try again',
  },
  badge: {
    expiry: {
      expired: 'Expired',
      today: 'Today',
      days: '{count}d',
      tenPlus: '10d+',
    },
    status: {
      sealed: 'Sealed',
      opened: 'Opened',
      partial: 'Partial',
      empty: 'Empty',
      discarded: 'Discarded',
    },
  },
  fridge: {
    staleStrip: {
      heading: 'Going stale',
      ariaLabel: 'Going stale',
      clearExpired: 'Clear expired',
      more: 'More',
      allAriaLabel: 'All going stale',
    },
    areaSpot: {
      empty: 'Empty',
      open: 'Open {area}',
      moreInside: 'More inside',
    },
  },
  home: {
    add: '+ Add',
  },
  inventory: {
    tile: { more: 'More for {name}' },
    fridgeView: {
      loading: 'Loading inventory',
      loadError: 'Failed to load inventory.',
      empty:
        'No items found. Add one with + Add, or share a receipt to the Telegram bot - you can ' +
        'also scan one from Receipts.',
    },
    consumption: {
      usedUp: 'Used up',
      editItem: 'Edit item',
      usedUpToast: 'Used up · {name}',
      usedUpError: 'Could not update {name}',
      bringBackError: 'Could not bring back {name}',
    },
    clearExpired: {
      title: { one: 'Clear {count} expired item?', other: 'Clear {count} expired items?' },
      cancel: 'Cancel',
      confirm: 'Yes, throw away',
      body:
        'This records them as thrown away, which is what the waste count is for. Anything ' +
        'you actually ate is better consumed from its card instead.',
      toast: {
        one: 'Thrown away · {count} item',
        other: 'Thrown away · {count} items',
      },
      error: {
        one: 'Could not clear {count} item',
        other: 'Could not clear {count} items',
      },
    },
    itemEdit: {
      cancel: 'Cancel',
      confirmDelete: 'Yes, delete',
      deleteBody:
        'Delete {name}? This removes the item; what it wasted stays on Gone. Use Mark as ' +
        'gone if it was thrown away.',
      save: 'Save',
      markAsGone: 'Mark as gone',
      putItBack: 'Put it back',
      delete: 'Delete',
      addedOn: 'Added {date}',
      fromLineAndText: 'From {store}, {date}: {line}',
      fromLine: 'From {store}, {date}',
      categoryLine: 'Category: {category}',
      noCategory: 'No category',
      change: 'Change…',
      changeProductDetails: 'Change product details…',
      expiry: 'Expiry',
      location: 'Location',
      loadingProductDetails: 'Loading product details…',
      productDetailsError: 'Could not load the product details for {name}.',
      backTo: 'Back to {name}',
      freezerDateNote:
        'Saving will give this a freezer date. Taking it back out later will not change it ' +
        'back — set the date yourself then.',
      freezerKeptNote: 'Your date will be kept, not the freezer one.',
      savedToast: 'Saved · {name}',
      // CL7: what a date edit taught the product, or why it taught nothing
      learnedToast: { one: '{name} now keeps {count} day', other: '{name} now keeps {count} days' },
      savedItemOnlyOpenedToast: 'Date saved for this item only · {name} is opened',
      savedItemOnlyFreezerToast: 'Date saved for this item only · {name} is in the freezer',
      savedItemOnlyNoPurchaseToast: 'Date saved for this item only · {name} has no purchase date',
      saveError: 'Could not save {name}',
      deletedToast: 'Deleted · {name}',
      goneElsewhereToast: 'No longer here · {name}',
      deleteError: 'Could not delete {name}',
      markedGoneToast: 'Marked as gone · {name}',
      backInKitchenToast: 'Back in the kitchen · {name}',
      // CL8 L3: the way into the split sheet (`split` below)
      notThis: 'This is not {name}…',
      loadingSources: 'Looking up where {name} came from…',
    },
    quickAdd: {
      title: 'Add to stock',
      newProduct: 'New product',
      category: 'Category',
      location: 'Location',
      expiry: 'Expiry',
      back: 'Back',
      add: 'Add',
      addedToast: 'Added · {name}',
      addError: 'Could not add {name}',
    },
    undo: {
      undo: 'Undo',
      undoDescribed: 'Undo {description}',
      error: 'Could not undo',
    },
  },
  shopping: {
    header: {
      title: 'Shopping',
      generate: 'Generate shopping list',
    },
    empty: 'Nothing on the list.',
    groups: {
      urgent: 'Urgent',
      normal: 'Normal',
      low: 'Low',
      other: 'Other',
    },
    bought: 'Bought ({count})',
    clearBought: 'Clear bought',
    boughtToast: 'Bought · {name}',
    undo: 'Undo',
    undoFailedToast: "Couldn't undo; it's still ticked",
    retry: 'Retry',
    updateError: 'Could not update {name}',
    removeError: 'Could not remove {name}',
    addError: 'Could not add {name}',
    clearedToast: {
      one: 'Cleared {count} item',
      other: 'Cleared {count} items',
    },
    clearError: 'Could not clear the bought items',
    quickAddRow: {
      placeholder: 'Add an item',
      nameLabel: 'Item name',
      amountPlaceholder: 'Amount',
      amountLabel: 'Amount',
      amountError: 'Enter a number greater than 0',
      unitLabel: 'Unit',
      add: 'Add',
    },
    itemRow: {
      markBought: 'Mark {name} bought',
      markNotBought: 'Mark {name} not bought',
      auto: 'Auto',
      urgent: 'Urgent',
      remove: 'Remove {name}',
    },
    generate: {
      title: 'Generate shopping list',
      cancel: 'Cancel',
      addToList: 'Add to list',
      checking: 'Checking stock…',
      nothingShort: 'Nothing is short.',
      new: 'New',
      raised: 'Raised',
      skipped: 'Skipped',
      addedToast: { one: 'Added {count} item', other: 'Added {count} items' },
      nothingToAdd: 'Nothing to add',
      checkError: 'Could not check low stock',
      generateError: 'Could not generate the list',
      sources: 'Sources',
      lowStock: 'Low stock',
      runout: 'Running out soon',
      noSource: 'Choose at least one source.',
      runsOut: 'runs out ~{date}',
      // Finnish only: English shows the server's own reason here
      skippedReason: 'the unit cannot be converted',
    },
  },
  gone: {
    title: 'Gone',
    howFarBack: 'How far back',
    windows: {
      sevenDays: '7 days',
      thirtyDays: '30 days',
      all: 'All',
    },
    thrownAway: 'Thrown away',
    finished: 'Finished',
    putItBack: 'Put it back',
    putBackAriaLabel: 'Put {name} back',
    putBackToast: 'Back in the kitchen · {name}',
    putBackError: 'Could not put {name} back',
    waste: {
      ariaLabel: 'Waste rate',
      notEnough: 'Not enough has gone in this window to show a rate yet.',
      trendHeading: 'Last 8 weeks',
      trendAriaLabel: 'Waste rate, last 8 weeks',
      trendTitleEmpty: '{week}: nothing gone',
      trendTitleCounted: '{week}: {discarded} of {total} ({percent} %)',
    },
    loadError: 'Could not load the history.',
    empty: 'Nothing has been thrown away or finished in this window.',
    showMore: 'Show more',
  },
  settings: {
    title: 'Settings',
    language: {
      heading: 'Display language',
      en: { name: 'English', hint: "Products' own names" },
      fi: { name: 'Suomi', hint: 'Finnish names where known' },
    },
    theme: {
      heading: 'Theme',
      system: { name: 'System', hint: 'Follow this device' },
      light: { name: 'Light', hint: 'Always light' },
      dark: { name: 'Dark', hint: 'Always dark' },
    },
    // Icon curation (operator ask 2026-10-03), shown only when the server has
    // ICON_CURATION_ENABLED set - the operator's own develop build, not every deployment.
    canonicalIcons: {
      heading: 'Canonical icons',
      empty: 'No icons marked yet',
      count: { one: '{count} icon marked', other: '{count} icons marked' },
      unmark: 'Unmark',
      downloadBundle: 'Download bundle',
    },
  },
  // Post-MVP frontier item 13, phase 3 (round 2026-10-03-3): the receipt, scan and area
  // screens, plus the product search the receipt review row uses. Appended at the end, after
  // `settings`, so a sibling's keys added inside that block do not conflict with this namespace
  // list. Printed receipt text (the store's own line, its name and its amounts) is data, never
  // translated here - only the app's own words around it are.
  receipt: {
    title: 'Receipt',
    auditLink: 'Audit view',
    backToReceipts: 'Back to receipts',
    loading: 'Loading receipt',
    stillReading: 'Still reading this receipt… it usually takes about a minute.',
    notFound: 'Receipt not found.',
    notRead: 'This receipt could not be read.',
    // Finnish only: English shows the server's own reason here
    failedHint: 'Try reading it again. If that does not help, take a new photo of the receipt.',
    readAgain: 'Read again',
    reprocessError: 'Could not queue this receipt',
    confirmedSummary: '{store}, {date}: already added to your stock.',
    methodOk: 'It was {label}.',
    methodNotOk: 'It was {label}, so names are as printed and nothing was categorised.',
    neverQueued: 'This receipt was never queued to be read.',
    unknownState: 'This receipt is in a state this app does not know: {status}.',
    readItNow: 'Read it now',
    itemsRead: {
      one: '{count} item read, {matched} already known',
      other: '{count} items read, {matched} already known',
    },
    readWithoutModel: 'Read without the AI model, so names are as printed.',
    readAgainWithModel: 'Read again with the model',
    pickCategory: 'Pick a category…',
    recoveredBadge: 'recovered',
    recoveredRawNeedsCategory: 'from the receipt text — pick a category',
    recoveredRaw: 'from the receipt text',
    completeness: {
      // Composed, not one sentence: `recovered` and `textLines` (when present) are
      // independent counts - "1 of 2 lines was …" has a plural noun (from the total) with a
      // singular verb (from the one recovered line) - so each piece picks its own form.
      countOfTotal: '{count} of {total}',
      lineNoun: { one: 'line', other: 'lines' },
      notRead: {
        one: 'was not read by the model — it is recovered below, please check it.',
        other: 'were not read by the model — they are recovered below, please check them.',
      },
      unaccounted: {
        one: '{count} line could not be read — see the receipt text.',
        other: '{count} lines could not be read — see the receipt text.',
      },
      mismatch:
        'The items add up to {sum} but the receipt total is {total} — something may be missing.',
      invalid: {
        one: "The model's answer had {count} unusable entry.",
        other: "The model's answer had {count} unusable entries.",
      },
    },
    addMissed: 'Add a missed item',
    handAdded: {
      listLabel: 'Added by hand',
      suffix: 'added by hand',
      remove: 'Remove',
      removeAriaLabel: 'Remove {name}',
    },
    text: {
      show: 'Show receipt text',
      hide: 'Hide receipt text',
    },
    staleWarning:
      'This receipt is from {date} — expiry dates are counted from then, so most items ' +
      'will be added already expired.',
    skippedCount: '{count} skipped',
    nothingSkipped: 'Nothing skipped',
    show: 'Show',
    hide: 'Hide',
    household: {
      one: '{count} household item · ',
      other: '{count} household items · ',
    },
    dismiss: 'Dismiss receipt',
    addCount: { one: 'Add {count} item', other: 'Add {count} items' },
    toast: {
      dismissed: 'Dismissed · {store}',
      added: { one: 'Added {count} item · {store}', other: 'Added {count} items · {store}' },
      addError: 'Could not add these items',
    },
    itemRow: {
      include: 'Include {name}',
      change: 'Change',
      changeAriaLabel: 'Change {name}',
      productNameLabel: 'Product name',
      findExisting: 'Find existing product',
      findExistingAriaLabel: 'Find a product for {name}',
      newProduct: 'New product: {term}',
      reanalyse: 'Re-analyse',
      whatIsIt: 'What is it?',
      whatIsItPlaceholder: 'What is it? e.g. cashew nuts',
      askAgain: 'Ask again',
      reanalyseError: 'Could not re-analyse this line',
      confirmOverwrite:
        'This row has been edited by hand. Replace it with the re-analysed result?',
      needName: 'Give this product a name to include it',
      needCategory: 'Pick a category to include it',
      newRow: 'New: {name}',
      uncertainBadge: 'Check',
      notThisNew: 'Not this: new product',
      expandAriaLabel: 'Edit {name}',
      reason: {
        selected: 'picked by the model',
        unverifiedAlias: 'a name we learned at {chain}',
        otherChainAlias: 'a name we learned at another shop',
        otherChainAliasAt: 'a name we learned at another shop ({chain})',
        modelName: 'a name the model taught',
        genericName: 'the read named it so',
      },
    },
    provenance: {
      known: 'known',
      auto: 'auto',
    },
  },
  receipts: {
    list: {
      title: 'Receipts',
      scanLink: 'Scan a receipt',
      noItemsRead: 'No items read',
      noItemsYet: 'No items read yet',
      itemSummary: {
        one: '{count} item, {matched} already known',
        other: '{count} items, {matched} already known',
      },
      loadError: 'Could not load receipts.',
      emptyPrefix: 'No receipts yet. Share one to the Telegram bot, or',
      emptyScanLink: 'scan one here',
    },
    banner: {
      waiting: {
        one: '{count} receipt waiting to review',
        other: '{count} receipts waiting to review',
      },
      reading: { one: 'Reading a receipt…', other: 'Reading {count} receipts…' },
      failed: {
        one: 'A receipt could not be read',
        other: '{count} receipts could not be read',
      },
    },
    statusChip: {
      uploaded: 'Not read yet',
      queued: 'Waiting to be read',
      processing: 'Reading',
      completed: 'Waiting for review',
      failed: 'Could not read',
      confirmed: 'Added to stock',
      waitingForGpu: 'Waiting for the GPU',
    },
    // `{day}` is "Monday" or "3 January", `{time}` a clock time (`lib/dates.ts`)
    gpuWait: {
      start: 'Reading should start at about {time}.',
      startOnDay: 'Reading should start on {day} at about {time}.',
      refused:
        'Reading has stopped: the GPU queue refused the request. Check the server settings.',
    },
    audit: {
      title: 'Receipt audit',
      backToReceipts: 'Back to receipts',
      fileGone: 'The original file is no longer available.',
      pdfInline: 'This browser cannot show the PDF inline.',
      openOriginal: 'Open the original',
      scannedAlt: 'The scanned receipt',
      outcome: {
        stocked: 'Stocked',
        household: 'Household',
        skipped: 'Skipped',
        removed: 'Removed from stock',
        pending: 'Pending',
      },
      reanalysed: 'Re-analysed',
      hint: ' · hint: "{hint}"',
      linesHeading: 'Lines',
      noLines: 'No lines were read from this receipt.',
      unlinkedHeading: 'Also created from this receipt (line unknown)',
      aProduct: 'a product',
      ocrTextLabel: 'OCR text',
      modelAnswerLabel: "Model's answer",
      modelAnswerRetryLabel: "Model's answer (retry)",
      show: 'Show {label}',
      hide: 'Hide {label}',
      notFound: 'Receipt not found.',
      goToReview: 'Go to the review screen',
    },
  },
  scan: {
    title: 'Scan a receipt',
    fileLabel: 'Receipt',
    fileHint: 'A PDF e-receipt, a screenshot, or a photo of a paper one.',
    storeLabel: 'Store (optional)',
    storePlaceholder: 'Read from the receipt when left empty',
    dateLabel: 'Purchase date (optional)',
    upload: 'Upload',
    uploadError: 'Could not upload the receipt. Try again.',
    uploadMany: { one: 'Upload', other: 'Upload {count} receipts' },
    manyHint: 'The store and date, if given, apply to every file.',
    progress: 'Uploading {current} of {total}',
    results: 'Results',
    resultUploaded: 'Uploaded',
    resultExisting: 'Already here',
    resultFailed: 'Failed: {message}',
    allReceipts: 'All receipts',
    sharedFailed:
      'The shared files could not be queued (not a receipt type, or too large). Try picking ' +
      'them here.',
  },
  area: {
    backToFridge: '← Fridge',
    notFound: 'No such part of the fridge.',
    nothingHere: 'Nothing here.',
  },
  productSearch: {
    label: 'Product',
    createNew: 'Create new: {term}',
    placeholder: 'Milk, ground beef, apples…',
  },
  // Post-MVP frontier item 13, phase 4 (round 2026-10-04-1): the products screen and the
  // product sheet with its names list. Appended at the end, after phase 3's `productSearch`.
  // A product's own name (`displayName()`), a receipt's printed name, a learned name and a
  // category's name are data and never pass through these keys - only the words around them.
  products: {
    title: 'Products',
    loading: 'Loading the catalog',
    count: { one: '{count} product', other: '{count} products' },
    guessesSuffix: ', {count} still using a category default',
    searchLabel: 'Search products',
    searchPlaceholder: 'Search',
    estimateGuesses: 'Estimate the guesses',
    reestimateAll: 'Re-estimate all (keeps yours)',
    view: {
      label: 'Show',
      category: 'By category',
      audit: 'Audit shelf lives',
    },
    loadError: 'Could not load the catalog.',
    nothingMatching: 'Nothing matching “{term}”.',
    empty: 'No products yet. They are created when you confirm a receipt.',
    shelfLife: {
      days: { one: '{count} day', other: '{count} days' },
      cook: '{days} · you set this',
      model: '{days} · estimated',
      category: '{days} · from the category',
    },
    size: {
      piece: 'one piece ≈ {grams} g',
      pack: 'one pack ≈ {grams} g',
    },
    audit: {
      label: 'Shelf-life audit',
      range: '{category} ({min}-{max} days)',
      outside: 'outside the usual range for {range}',
      nearShortest: 'near the shortest for {range}',
      nearLongest: 'near the longest for {range}',
    },
    proposal: {
      nothingAll: 'Nothing to estimate: every shelf life is one you set.',
      nothingGuesses: 'Nothing to estimate: no product is still using its category default.',
      agreed: 'Asked about {count}; the model agreed with what is already stored.',
      label: 'Proposed shelf lives',
      wouldChange: '{changed} of {count} would change. Nothing is saved yet.',
      change: '{from} → {to} days',
      save: 'Save {count}',
      discard: 'Discard',
    },
    emojiReview: {
      label: 'Emoji to confirm',
      heading: 'Emoji to confirm ({count})',
      confirm: 'Confirm',
      reject: 'Reject',
      confirmError: 'Could not confirm this emoji',
      rejectError: 'Could not reject this emoji',
    },
    toast: {
      // English has always said "shelf lives" for any count; both forms keep that text
      // byte-identical, while Finnish needs its own singular.
      saved: {
        one: 'Saved {count} shelf lives{redated}',
        other: 'Saved {count} shelf lives{redated}',
      },
      redated: { one: ', {count} item re-dated', other: ', {count} items re-dated' },
      modelError: 'Could not reach the model',
    },
  },
  productSheet: {
    title: 'Edit {name}',
    saved: 'Saved {name}',
    saveError: 'Could not save this product',
    keepOldName: {
      question: "Keep '{name}' as another name for this product?",
      keep: 'Keep',
      forget: 'Forget it',
    },
    units: { pcs: 'pcs', g: 'g', dl: 'dl', tsp: 'tsp', tbsp: 'tbsp' },
    icon: {
      legend: 'Icon',
      hintLabel: 'Hint for the image',
      hintPlaceholder: 'optional, e.g. oval rye pastry with rice filling',
      emojiWins: 'Showing the emoji. Choose "No emoji" to use a generated icon.',
      regenerate: 'Regenerate',
      useCategoryEmoji: 'Use category emoji',
      keepCanonical: 'Keep as canonical',
      canonical: 'Canonical ✓',
      notConfigured: 'Icon generation is not configured on this server',
      pending: 'Generating… this takes a few minutes',
      failed: 'Could not generate one this time. Try again, perhaps with a hint.',
      cleared: 'Showing the category emoji',
      notGenerated: 'Not generated yet',
      regenerateError: 'Could not ask for a new image',
      clearError: 'Could not change the icon',
      canonicalError: 'Could not change the canonical mark',
    },
    emoji: {
      legend: 'Emoji',
      proposed: 'A guess, waiting to be confirmed',
      cook: 'Your own choice',
      exact: 'Exact match',
      confirm: 'Confirm',
      reject: 'Reject',
      pickLabel: 'Pick an emoji',
      none: 'No emoji',
      pickError: 'Could not change the emoji',
      confirmError: 'Could not confirm this emoji',
      rejectError: 'Could not reject this emoji',
    },
    fields: {
      name: 'Name',
      finnishName: 'Finnish name',
      finnishPlaceholder: 'e.g. Maito',
      finnishProposed: 'Proposed by the model; shown in Suomi until you change it',
      finnishOwn: 'Your own name, shown in Suomi',
      finnishBlank:
        'Blank until proposed, or typed here; English shows the canonical name either way',
      keepsFor: 'Keeps for',
      keepsForHintCategory: 'days, sealed; follows the category',
      keepsForHint: 'days, sealed',
      opened: 'Once opened',
      openedHint: 'days, blank if unknown',
      frozen: 'Once frozen',
      frozenHint: "days, blank for the category's",
      piece: 'One piece',
      pack: 'One pack',
      gramsHint: 'grams, blank if unknown',
      minStock: 'Minimum stock',
      minStockHint: '{unit}, blank for no auto shopping',
      unit: 'Counted in',
    },
    names: {
      heading: 'Matching names',
      hint: 'Receipt lines with these words land on this product without asking the model.',
      source: {
        canonical: 'name',
        cook: 'yours',
        auto: 'auto',
        known: 'known',
      },
      remove: 'Remove {word}',
      confirmRemove: 'Confirm remove {word}',
      removeArmed: 'Remove?',
      removed: '"{word}" no longer finds this product',
      removeError: 'Could not remove "{word}"',
    },
  },
  // CL8 L3 (round 2026-10-06-3): "This is not X" - move wrongly joined items off a product
  // onto an existing or a new one, and undo it. Appended at the end, after `productSheet`.
  split: {
    title: 'Move off {name}',
    intro: {
      one: '{count} item is moving off {name}.',
      other: '{count} items are moving off {name}.',
    },
    targetLabel: 'Move to',
    newProduct: 'New product',
    existingProduct: 'Existing product',
    nameLabel: 'New product name',
    namePlaceholder: 'What it really is, e.g. Karelian stew',
    category: 'Category',
    pickedTarget: 'Moving to {name}',
    changeTarget: 'Change',
    sameProduct: 'That is {name} itself — pick another product.',
    alsoMoveGroup: {
      one: 'Also move the {count} other item that came via {label} ({chain})',
      other: 'Also move the {count} other items that came via {label} ({chain})',
    },
    alsoMoveGroupNoChain: {
      one: 'Also move the {count} other item that came via {label}',
      other: 'Also move the {count} other items that came via {label}',
    },
    alsoMoveManual: {
      one: 'Also move the {count} other item added by hand',
      other: 'Also move the {count} other items added by hand',
    },
    keysNoteNew: 'Next receipts with {label} go to the new product',
    keysNoteExisting: 'Next receipts with {label} go to {name}',
    move: 'Move',
    cancel: 'Cancel',
    nameExists: '{name} already exists. Move to it instead?',
    moveToExisting: 'Move to {name}',
    error: 'Could not move the items',
    movedToast: {
      one: 'Moved {count} item to {name}',
      other: 'Moved {count} items to {name}',
    },
    undo: 'Undo',
    undoneToast: {
      one: 'Moved {count} item back to {name}',
      other: 'Moved {count} items back to {name}',
    },
    undoStale: 'Could not undo: the items have changed since',
    undoError: 'Could not undo the move',
    shelfLifeNote: {
      one: '{name} still keeps {count} day — check it on the product',
      other: '{name} still keeps {count} days — check it on the product',
    },
    sources: {
      heading: 'Sources',
      hint: "Where this product's items came from. Move a group that is really something else.",
      manual: 'Added by hand',
      counts: '{active} in stock · {total} total',
      dates: '{first} – {last}',
      moveThese: 'Move these…',
      moveTheseLabel: 'Move these: {label}',
    },
  },
  // Why the server refused something (FI2), by its `ErrorCode` (backend/app/api/errors.py) or
  // a `detail.code` a screen can meet. Finnish shows these; English shows the server's own
  // message, which says the same and can be more exact. A code with no text here falls back
  // to the caller's own (`lib/errorText.ts`).
  errors: {
    not_found: 'This is no longer here. It may have been removed on another device.',
    insufficient_stock: 'There is less of this left than the screen showed. Check it and try again.',
    already_exists: 'There is already one like this. Use that one, or pick another name.',
    still_in_use: 'This cannot be deleted while something still uses it.',
    item_discarded: 'This was thrown away. Put it back first, on the Gone page.',
    undo_stale: 'Something newer has happened since, so nothing was undone.',
    product_not_found: 'The chosen product no longer exists. Pick another one.',
    category_required: 'A new product needs a category. Pick one.',
    name_too_long: 'The name is too long. Make it shorter.',
    icon_generation_off: 'Icon generation is not configured on this server. Pick an emoji instead.',
    emoji_already_shown: 'This product shows an emoji. Choose "No emoji" first.',
    emoji_not_proposed: 'There is no emoji waiting to be confirmed any more.',
    unsupported_file_type: 'This file type cannot be read. Use a PDF or a picture.',
    file_too_large: 'The file is too large. Use a smaller picture or PDF.',
    receipt_duplicate: 'This receipt is already here. Find it in the receipt list.',
    receipt_being_read: 'This receipt is already waiting or being read. Give it a moment.',
    receipt_already_read: 'This receipt has already been read. Open it again to review it.',
    receipt_already_confirmed: 'This receipt has already been added to your stock.',
    receipt_not_reviewable: 'This receipt cannot be reviewed now. Open it again to see why.',
    receipt_changed: 'The receipt has changed since you opened it. Open it again.',
    hint_too_long: 'The hint is too long. Make it shorter.',
    model_unavailable: 'The AI model cannot be reached right now. Try again in a moment.',
    model_timeout: 'The AI model did not answer in time. Try again.',
    model_answer_unusable: 'The AI model gave no usable answer. Try again, perhaps with a hint.',
    gpu_busy: 'The GPU is busy. Try again in a while.',
    gpu_queue_refused: 'The GPU queue refused the request. Check the server settings.',
    auth: 'The server did not accept this device. Check the server settings.',
  },
  categories: {
    meat: 'Meat & Poultry',
    fish: 'Fish & Seafood',
    dairy: 'Dairy & Eggs',
    cheese: 'Cheese',
    produce: 'Fresh Produce',
    fruits: 'Fruits',
    bread: 'Bread & Bakery',
    ready_meals: 'Ready Meals',
    frozen: 'Frozen Foods',
    pantry: 'Pantry Staples',
    beverages: 'Beverages',
    condiments: 'Condiments & Sauces',
    spices: 'Spices & Herbs',
    snacks: 'Snacks',
  },
}

// Deliberately not `as const`: a literal type per string would make `fi.ts` a type error for
// every key whose Finnish text differs from the English one, which is all of them. Plain
// `string` (and `{ one: string; other: string }` for the plural pairs) is what lets `Messages`
// check *shape* - every key present, a plural pair where English has one - without pinning the
// value.
export type Messages = typeof en
