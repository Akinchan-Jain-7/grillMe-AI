import type { ReactNode } from 'react'

import { Button } from '@/components/ui/button'
import { Card } from '@/components/ui/card'

/** Shared frame for the login, register, forgot and reset forms. */
export function AuthCard({
  title,
  subtitle,
  submitLabel,
  pending,
  error,
  onSubmit,
  children,
  footer,
}: {
  title: string
  subtitle: string
  submitLabel: string
  pending: boolean
  error?: string | null
  onSubmit: () => void
  children: ReactNode
  footer?: ReactNode
}) {
  return (
    <div className="flex justify-center px-4 py-12 sm:py-20">
      <Card className="w-full max-w-sm p-6">
        <h1 className="text-xl font-semibold">{title}</h1>
        <p className="text-muted-foreground mt-1 text-sm">{subtitle}</p>
        <form
          className="mt-6 flex flex-col gap-4"
          onSubmit={(e) => {
            e.preventDefault()
            onSubmit()
          }}
          noValidate
        >
          {children}
          {error ? (
            <p role="alert" className="text-danger text-sm">
              {error}
            </p>
          ) : null}
          <Button type="submit" loading={pending} className="w-full">
            {submitLabel}
          </Button>
        </form>
        {footer ? (
          <div className="text-muted-foreground mt-6 text-center text-sm">{footer}</div>
        ) : null}
      </Card>
    </div>
  )
}
