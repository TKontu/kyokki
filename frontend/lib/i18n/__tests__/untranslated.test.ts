/**
 * @jest-environment node
 *
 * No text in the code that skips the dictionary (FI3).
 *
 * Walks every source file under `app/` and `components/` and fails on a literal with letters in
 * a place the cook reads: JSX text, a text-bearing attribute or property (`aria-label`, `title`,
 * `label: ...`), a toast, an error's fallback, and what is filled into a translation. It looks
 * through `?:`, `&&`, `||`, `??`, `+`, template strings, lists and callbacks in those places. It
 * also fails on `t('some.key')` when `en.ts` has no such key, which `t` would print as it is.
 *
 * What it cannot see:
 * - text that reaches a screen through a variable, a function's return value or a prop whose
 *   name does not sound like text, and anything in `lib/` or `hooks/`;
 * - a key put together at run time (`t(`errors.${code}`)`) or held in a constant;
 * - a key inside an expression passed to `t()`, such as `t(x || 'some.key')`;
 * - a toast function destructured from `useToast()` and called under another name;
 * - text that comes from the API, and Finnish that is wrong or still English in `fi.ts`.
 */

import { readdirSync, readFileSync } from 'node:fs'
import { join, relative, sep } from 'node:path'
import * as ts from 'typescript'
import { en } from '../en'

const ROOT = join(__dirname, '..', '..', '..')

interface Finding {
  file: string
  line: number
  text: string
  problem: 'untranslated text' | 'no such key'
}

/** Text that is right as it stands; without `texts`, the whole file or folder. An entry that
 * matches nothing any more fails the test. */
const ALLOWED: { file: RegExp; texts?: string[]; reason: string }[] = [
  { file: /^app\/components-demo\//, reason: 'demo pages, linked from nowhere the cook goes' },
  { file: /^components\/fridge-mocks\//, reason: 'drawings only the demo pages show' },
  {
    file: /^components\/inventory\/ExpiryBadge\.tsx$/,
    texts: ['warning', 'scanned'],
    reason: 'only a demo page shows this badge',
  },
  { file: /^app\/page\.tsx$/, texts: ['Kyokki'], reason: 'the brand name' },
  { file: /^components\/fridge\/CieloFridge\.tsx$/, texts: ['Kyokki'], reason: 'the brand name' },
  {
    file: /^app\/layout\.tsx$/,
    texts: [
      'Kyokki - Kitchen Inventory System',
      'Smart kitchen inventory management - track all your groceries, dry goods, and consumables with receipt scanning',
    ],
    reason: 'the browser tab: the server writes it, and only the device knows its language',
  },
  {
    file: /^app\/manifest\.ts$/,
    texts: ['Kitchen inventory: what is in the fridge, and what is about to go off.'],
    reason: 'the install prompt: written by the server as well',
  },
  { file: /^app\/manifest\.ts$/, texts: ['title', 'text'], reason: 'form field names' },
  { file: /^components\/ui\/Skeleton\.tsx$/, texts: ['rounded h-4'], reason: 'class names' },
]

// --- The walk -----------------------------------------------------------------------------

/** Attribute and property names whose value the cook reads or hears. */
const TEXT_NAME =
  /^(aria-(label|description|placeholder|roledescription|valuetext)|alt|children|.*(label|title|placeholder|text|message|description|heading|hint|caption|tooltip))$/i

const TOAST = /toast/i
/** Only letters have a case; signs, digits and emoji do not. */
const hasLetter = (text: string) => text.toLowerCase() !== text.toUpperCase()

/** `&nbsp;` and the like are not words. */
const withoutEntities = (text: string) => text.replace(/&#?\w+;/g, ' ')

function keyExists(key: string): boolean {
  let node: unknown = en
  for (const part of key.split('.')) {
    if (typeof node !== 'object' || node === null || !Object.hasOwn(node, part)) return false
    node = (node as Record<string, unknown>)[part]
  }
  return typeof node === 'string' || (typeof node === 'object' && node !== null && 'other' in node)
}

const isFunction = (node: ts.Node): node is ts.ArrowFunction | ts.FunctionExpression =>
  ts.isArrowFunction(node) || ts.isFunctionExpression(node)

function scan(file: string, source: string): Finding[] {
  const tree = ts.createSourceFile(file, source, ts.ScriptTarget.Latest, true, ts.ScriptKind.TSX)
  const found = new Map<string, Finding>()

  const report = (node: ts.Node, raw: string, problem: Finding['problem']) => {
    const text = raw.replace(/\s+/g, ' ').trim()
    const start = node.getStart(tree)
    const line = tree.getLineAndCharacterOfPosition(start).line + 1
    found.set(`${start} ${problem}`, { file, line, text, problem })
  }
  const literal = (node: ts.Node, text: string) => {
    if (hasLetter(text)) report(node, text, 'untranslated text')
  }

  /** Every literal `node` can come out as, or be put together from, when it is shown. */
  const shown = (node: ts.Node | undefined): void => {
    if (!node) return
    if (ts.isStringLiteralLike(node)) return literal(node, node.text)
    if (ts.isTemplateExpression(node)) {
      literal(node, [node.head, ...node.templateSpans.map((span) => span.literal)].map((part) => part.text).join('…'))
      return node.templateSpans.forEach((span) => shown(span.expression))
    }
    if (ts.isConditionalExpression(node)) {
      shown(node.whenTrue)
      return shown(node.whenFalse)
    }
    if (ts.isBinaryExpression(node)) {
      const operator = node.operatorToken.kind
      const eitherSide = [
        ts.SyntaxKind.BarBarToken,
        ts.SyntaxKind.QuestionQuestionToken,
        ts.SyntaxKind.PlusToken,
      ].includes(operator)
      if (eitherSide) shown(node.left)
      if (eitherSide || operator === ts.SyntaxKind.AmpersandAmpersandToken) shown(node.right)
      return
    }
    if (
      ts.isParenthesizedExpression(node) ||
      ts.isAsExpression(node) ||
      ts.isSatisfiesExpression(node) ||
      ts.isNonNullExpression(node) ||
      ts.isJsxExpression(node)
    ) {
      return shown(node.expression)
    }
    if (ts.isArrayLiteralExpression(node)) return node.elements.forEach(shown)
    if (ts.isCallExpression(node) && ts.isPropertyAccessExpression(node.expression)) {
      // `['a', b].join(' · ')`, `'a'.concat(b)`, `rows.map((row) => `${row} left`)`
      shown(node.expression.expression)
      if (['map', 'flatMap'].includes(node.expression.name.text)) node.arguments.forEach(shown)
      return
    }
    if (isFunction(node)) {
      if (!ts.isBlock(node.body)) return shown(node.body)
      const returns = (child: ts.Node): void => {
        if (ts.isReturnStatement(child)) return shown(child.expression)
        if (!isFunction(child)) ts.forEachChild(child, returns)
      }
      returns(node.body)
    }
  }

  /** The keys `node` can come out as, each of which has to exist. */
  const key = (node: ts.Node | undefined): void => {
    if (!node) return
    if (ts.isStringLiteralLike(node)) {
      if (!keyExists(node.text)) report(node, node.text, 'no such key')
    } else if (ts.isConditionalExpression(node)) {
      key(node.whenTrue)
      key(node.whenFalse)
    } else if (ts.isParenthesizedExpression(node)) {
      key(node.expression)
    }
  }

  const call = (node: ts.CallExpression) => {
    const { expression: callee, arguments: args } = node
    if (ts.isPropertyAccessExpression(callee)) {
      // `window.confirm(...)` and `globalThis.confirm(...)` read the same as a bare call
      if (
        ts.isIdentifier(callee.expression) &&
        ['window', 'globalThis'].includes(callee.expression.text) &&
        ['alert', 'confirm', 'prompt'].includes(callee.name.text)
      ) {
        shown(args[0])
        return
      }
      const isToast = TOAST.test(callee.expression.getText(tree))
      if (isToast && ['success', 'error'].includes(callee.name.text)) shown(args[0])
      return
    }
    if (!ts.isIdentifier(callee)) return
    if (callee.text === 't') {
      key(args[0])
      // What is filled into the text is read with it
      if (args[1] && ts.isObjectLiteralExpression(args[1])) {
        for (const each of args[1].properties) {
          if (ts.isPropertyAssignment(each)) shown(each.initializer)
        }
      }
    }
    // `errorText(error, fallback)`: the fallback is what the cook reads
    if (callee.text === 'errorText') shown(args[1])
    if (['alert', 'confirm', 'prompt'].includes(callee.text)) shown(args[0])
  }

  const visit = (node: ts.Node): void => {
    if (ts.isJsxText(node)) literal(node, withoutEntities(node.text))
    else if (ts.isJsxExpression(node) && !ts.isJsxAttribute(node.parent)) shown(node)
    else if (ts.isJsxAttribute(node) && TEXT_NAME.test(node.name.getText(tree))) shown(node.initializer)
    else if (
      ts.isPropertyAssignment(node) &&
      (ts.isIdentifier(node.name) || ts.isStringLiteral(node.name)) &&
      TEXT_NAME.test(node.name.text)
    ) {
      shown(node.initializer)
    } else if (ts.isCallExpression(node)) call(node)
    ts.forEachChild(node, visit)
  }
  visit(tree)
  return Array.from(found.values()).sort((a, b) => a.line - b.line)
}

function sourceFiles(directory: string): string[] {
  return readdirSync(directory, { withFileTypes: true }).flatMap((entry) => {
    const path = join(directory, entry.name)
    if (entry.isDirectory()) {
      return ['__tests__', '__fixtures__'].includes(entry.name) ? [] : sourceFiles(path)
    }
    return /\.tsx?$/.test(entry.name) ? [path] : []
  })
}

const allows = (entry: (typeof ALLOWED)[number], finding: Finding) =>
  finding.problem === 'untranslated text' &&
  entry.file.test(finding.file) &&
  (entry.texts === undefined || entry.texts.includes(finding.text))

// --- The tree -----------------------------------------------------------------------------

describe('the app and its components', () => {
  const files = ['app', 'components'].flatMap((directory) => sourceFiles(join(ROOT, directory)))
  const findings = files.flatMap((path) =>
    scan(relative(ROOT, path).split(sep).join('/'), readFileSync(path, 'utf8'))
  )

  it('are all walked', () => {
    expect(files.length).toBeGreaterThan(50)
  })

  it('show no text that skips lib/i18n, and name no key it does not have', () => {
    const open = findings.filter((finding) => !ALLOWED.some((entry) => allows(entry, finding)))

    // Read as "file:line  problem: text". Put the text in lib/i18n/en.ts and fi.ts and show it
    // with t(), or, if it is the same in every language, add it to ALLOWED with the reason.
    expect(open.map((f) => `${f.file}:${f.line}  ${f.problem}: ${f.text}`)).toEqual([])
  })

  it('still need every exception in the list', () => {
    const each = ALLOWED.flatMap((entry) =>
      entry.texts ? entry.texts.map((text) => ({ ...entry, texts: [text] })) : [entry]
    )
    const unused = each.filter((entry) => !findings.some((finding) => allows(entry, finding)))

    expect(unused).toEqual([])
  })
})

// --- The walk itself ----------------------------------------------------------------------

describe('the walk', () => {
  const texts = (source: string) => scan('sample.tsx', source).map((finding) => finding.text)

  it.each([
    ['JSX text', '<p>Nothing here</p>', ['Nothing here']],
    ['Finnish is no better', '<p>Ei mitään</p>', ['Ei mitään']],
    ['a string child', "<p>{'Nothing here'}</p>", ['Nothing here']],
    ['an attribute', '<button aria-label="Close" />', ['Close']],
    ['an attribute expression', "<input placeholder={'Milk'} />", ['Milk']],
    ["a component's own text prop", '<Sheet emptyText="None yet" />', ['None yet']],
    ['both sides of ?:', "<p>{busy ? 'Saving' : 'Save'}</p>", ['Saving', 'Save']],
    ['?: in an attribute', "<a title={busy ? 'Busy' : t('gone.title')} />", ['Busy']],
    ['&&', "<p>{late && 'Too late'}</p>", ['Too late']],
    ['a fallback', "<p>{name || 'No name'}{other ?? 'None'}</p>", ['No name', 'None']],
    ['a template string', '<p>{`${count} left`}</p>', ['… left']],
    ['a literal inside a template', "<p>{`${late ? 'Late' : ''} ·`}</p>", ['Late']],
    ['joined strings', "<p>{'Added ' + name}</p>", ['Added']],
    ['a joined list', "<p>{[name, 'used up'].join(' · ')}</p>", ['used up']],
    ['a callback', "<p>{rows.map((row) => row.name + ' left')}</p>", ['left']],
    ['a callback with a body', "<p>{rows.map((row) => { return 'One' })}</p>", ['One']],
    ['a toast', "toast.success('Saved')", ['Saved']],
    ['a toast in a template', 'toast.error(`Could not save ${name}`)', ['Could not save …']],
    ["a toast's action", "toast.success(t('gone.title'), { action: { label: 'Undo' } })", ['Undo']],
    ['a window.confirm', "window.confirm('Discard changes?')", ['Discard changes?']],
    ["an error's fallback", "errorText(error, 'It failed')", ['It failed']],
    ['an option', "const options = [{ value: 'a', label: 'Pantry' }]", ['Pantry']],
    ['props for later', "const props = { 'aria-label': 'Close' }", ['Close']],
    ['filled into a translation', "t('gone.putBackToast', { name: name || 'item' })", ['item']],
  ])('catches %s', (_, source, expected) => {
    expect(texts(source)).toEqual(expected)
  })

  it.each([
    ['a translation', "<p title={t('gone.title')}>{t('gone.empty')}</p>"],
    ['data', '<p aria-label={item.name}>{item.name} · {count}</p>'],
    ['signs, digits and emoji', '<p title="…">↶ 100 % · 🗑&nbsp;&middot;</p>'],
    ['names nobody reads', '<p className="flex" id="a" role="alert" aria-labelledby="b" data-x="y" />'],
    ['a condition', "<p>{state === 'open' ? 1 : 2}{kind === 'open' && name}</p>"],
    ['code', "const kind = 'open'; log('opened'); import('x')"],
    ['a comment', '<p>{/* Nothing here */}</p>'],
    ['a nested class name', '<p>{open && <b className="bold">{name}</b>}</p>'],
  ])('leaves %s alone', (_, source) => {
    expect(texts(source)).toEqual([])
  })

  it('names the file, the line and what is wrong', () => {
    expect(scan('app/x.tsx', "<p>\n  {t('gone.title')}\n  Gone\n</p>")).toEqual([
      { file: 'app/x.tsx', line: 3, text: 'Gone', problem: 'untranslated text' },
    ])
  })

  it('catches a key the dictionary does not have, also inside ?:', () => {
    const source = "t('gone.titel'); t(a ? 'gone.title' : 'gone.nope'); t('gone'); t('products.count')"

    expect(scan('x.tsx', source).map(({ text, problem }) => [text, problem])).toEqual([
      ['gone.titel', 'no such key'],
      ['gone.nope', 'no such key'],
      ['gone', 'no such key'],
    ])
  })
})
