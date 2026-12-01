import { useMutation } from '@tanstack/react-query'
import { useState } from 'react'
import { Link, useNavigate, useSearchParams } from 'react-router'
import { toast } from 'sonner'

import { Field, Input } from '@/components/ui/input'
import { api, unwrap } from '@/lib/api'

import { AuthCard } from './AuthCard'

export default function ResetPage() {
  const [params] = useSearchParams()
  const navigate = useNavigate()
  const token = params.get('token') ?? ''
  const [password, setPassword] = useState('')
  const [confirm, setConfirm] = useState('')
  const [localError, setLocalError] = useState<string | null>(null)

  const reset = useMutation({
    mutationFn: async () =>
      unwrap(
        await api.POST('/api/v1/auth/reset-password', {
          body: { token, new_password: password },
        }),
      ),
    onSuccess: () => {
      toast.success('Password updated. Log in with your new password.')
      void navigate('/login', { replace: true })
    },
  })

  function submit() {
    if (password.length < 8) {
      setLocalError('Use at least 8 characters.')
      return
    }
    if (password !== confirm) {
      setLocalError("The passwords don't match.")
      return
    }
    setLocalError(null)
    reset.mutate()
  }

  if (!token) {
    return (
      <AuthCard
        title="Link missing"
        subtitle="Open the reset link from your email, or ask for a new one."
        submitLabel="Request a new link"
        pending={false}
        onSubmit={() => void navigate('/forgot')}
      >
        <span />
      </AuthCard>
    )
  }

  return (
    <AuthCard
      title="Set a new password"
      subtitle="You'll be logged out on every device."
      submitLabel="Update password"
      pending={reset.isPending}
      error={localError ?? reset.error?.message}
      onSubmit={submit}
      footer={
        <Link className="text-accent font-medium hover:underline" to="/forgot">
          Need a new link?
        </Link>
      }
    >
      <Field label="New password" htmlFor="password">
        <Input
          id="password"
          type="password"
          autoComplete="new-password"
          value={password}
          onChange={(e) => {
            setPassword(e.target.value)
          }}
        />
      </Field>
      <Field label="Confirm password" htmlFor="confirm">
        <Input
          id="confirm"
          type="password"
          autoComplete="new-password"
          value={confirm}
          onChange={(e) => {
            setConfirm(e.target.value)
          }}
        />
      </Field>
    </AuthCard>
  )
}
