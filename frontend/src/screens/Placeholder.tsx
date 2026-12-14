// Tabs whose screens come later: Add and Review in step 5c, Insights in step 8.

import { Link } from 'react-router'

import { ScreenHeader, ScreenMain } from '../components/Shell'
import { Glass } from '../components/ui'
import { useReviewCount } from '../lib/reviewCount'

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

export function ReviewPlaceholder() {
  const { count } = useReviewCount()
  const waiting =
    count === null ? 'Counting the review queue' : `${count} waiting for review.`
  return (
    <>
      <ScreenHeader>
        <h1 className="font-headline text-headline-lg text-dark-on-surface">Review</h1>
      </ScreenHeader>
      <ScreenMain>
        <Glass className="flex flex-col gap-gutter-md p-gutter-xl">
          <p className="font-title text-title-lg text-dark-on-surface">{waiting}</p>
          <p className="font-body text-body-md text-dark-on-surface-variant">
            The review screen comes next. Until then, confirmed transactions are in{' '}
            <Link to="/transactions" className="text-dark-primary">
              Activity
            </Link>
            .
          </p>
        </Glass>
      </ScreenMain>
    </>
  )
}
