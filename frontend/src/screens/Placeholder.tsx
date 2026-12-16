// Tabs whose screens come later: Insights in step 8.

import { ScreenHeader, ScreenMain } from '../components/Shell'
import { Glass } from '../components/ui'

export function Placeholder({ title, text }: { title: string; text: string }) {
  return (
    <>
      <ScreenHeader>
        <h1 className="font-headline text-headline-lg text-dark-on-surface">{title}</h1>
      </ScreenHeader>
      <ScreenMain>
        <Glass className="p-gutter-xl">
          <p className="font-body text-body-lg text-dark-on-surface-variant">{text}</p>
        </Glass>
      </ScreenMain>
    </>
  )
}
