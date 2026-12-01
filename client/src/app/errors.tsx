import { Flame } from 'lucide-react'
import { isRouteErrorResponse, Link, useRouteError } from 'react-router'

import { Button } from '@/components/ui/button'

function ErrorScreen({ title, message }: { title: string; message: string }) {
  return (
    <div className="flex min-h-[60vh] flex-col items-center justify-center gap-4 px-4 text-center">
      <span className="bg-accent-soft text-accent inline-flex size-12 items-center justify-center rounded-xl">
        <Flame className="size-6" aria-hidden />
      </span>
      <h1 className="text-2xl font-semibold">{title}</h1>
      <p className="text-muted-foreground max-w-md">{message}</p>
      <Button asChild>
        <Link to="/">Back to safety</Link>
      </Button>
    </div>
  )
}

export function NotFoundPage() {
  return (
    <ErrorScreen
      title="This page got grilled a little too long"
      message="We couldn't find what you were looking for. It may have moved, or never existed."
    />
  )
}

export function RouteErrorPage() {
  const error = useRouteError()
  if (isRouteErrorResponse(error) && error.status === 404) return <NotFoundPage />
  return (
    <ErrorScreen
      title="Something went wrong"
      message="An unexpected error happened. Refresh the page or head back home."
    />
  )
}
