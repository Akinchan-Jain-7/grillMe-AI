import { useMutation } from '@tanstack/react-query'
import { useState } from 'react'
import { Link } from 'react-router'

import { Field, Input } from '@/components/ui/input'
import { api, unwrap } from '@/lib/api'

import { AuthCard } from './AuthCard'

export default function ForgotPage() {
  const [email, setEmail] = useState('')
  const forgot = useMutation({
    mutationFn: async () =>
      unwrap(await api.POST('/api/v1/auth/forgot-password', { body: { email } })),
  })

  if (forgot.isSuccess) {
    return (
      <AuthCard
        title="Check your inbox"
        subtitle={forgot.data.detail}
        submitLabel="Send again"
        pending={false}
        onSubmit={() => {
          forgot.mutate()
        }}
        footer={
          <Link className="text-accent font-medium hover:underline" to="/login">
            Back to log in
          </Link>
        }
      >
        <p className="text-muted-foreground text-sm">
          The link works once and expires in 30 minutes.
        </p>
      </AuthCard>
    )
  }

  return (
    <AuthCard
      title="Forgot your password?"
      subtitle="We'll email you a link to set a new one."
      submitLabel="Send reset link"
      pending={forgot.isPending}
      error={forgot.error?.message}
      onSubmit={() => {
        forgot.mutate()
      }}
      footer={
        <Link className="text-accent font-medium hover:underline" to="/login">
          Back to log in
        </Link>
      }
    >
      <Field label="Email" htmlFor="email">
        <Input
          id="email"
          type="email"
          autoComplete="email"
          required
          value={email}
          onChange={(e) => {
            setEmail(e.target.value)
          }}
        />
      </Field>
    </AuthCard>
  )
}
