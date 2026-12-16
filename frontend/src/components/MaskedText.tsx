// Exactly what the LLM received, with the [TYPE_N] placeholders in primary. The text is
// split into React text nodes, never parsed as HTML, so a message can't inject markup.

const PLACEHOLDER = /(\[[A-Z]+_\d+\])/

export function MaskedText({ text }: { text: string }) {
  // split() with a capturing group keeps the placeholders at the odd indexes.
  const parts = text.split(PLACEHOLDER)
  return (
    <p className="whitespace-pre-wrap break-words rounded border border-dark-outline-variant/25 bg-dark-surface-container-lowest p-gutter-md font-mono text-mono-sm text-dark-on-surface">
      {parts.map((part, i) =>
        i % 2 === 1 ? (
          <span key={i} className="text-dark-primary">
            {part}
          </span>
        ) : (
          part
        ),
      )}
    </p>
  )
}

/** The original message of a failed item, plain: shown only to you, never sent to the LLM. */
export function PlainText({ text }: { text: string }) {
  return (
    <p className="whitespace-pre-wrap break-words rounded border border-dark-outline-variant/25 bg-dark-surface-container-lowest p-gutter-md font-mono text-mono-sm text-dark-on-surface">
      {text}
    </p>
  )
}
