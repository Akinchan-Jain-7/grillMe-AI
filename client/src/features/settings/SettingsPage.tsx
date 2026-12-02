import { useMutation, useQueryClient } from '@tanstack/react-query'
import { Download, Trash2 } from 'lucide-react'
import { useState } from 'react'
import { toast } from 'sonner'

import { Button } from '@/components/ui/button'
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card'
import { ConfirmDialog } from '@/components/ui/dialog'
import { ErrorState, Skeleton } from '@/components/ui/feedback'
import { Field, Input } from '@/components/ui/input'
import { api, unwrap, useMe } from '@/lib/api'
import { clearTokens } from '@/lib/auth'

export default function SettingsPage() {
  const me = useMe()
  if (me.isPending) return <Skeleton className="h-96" />
  if (me.isError) return <ErrorState message={me.error.message} onRetry={() => void me.refetch()} />
  const demo = me.data.is_demo

  return (
    <div className="mx-auto flex max-w-2xl flex-col gap-6">
      <div>
        <h1 className="text-2xl font-semibold">Settings</h1>
        <p className="text-muted-foreground">{me.data.email}</p>
        {demo ? (
          <p className="bg-accent-soft text-accent mt-3 rounded-lg p-3 text-sm">
            This is the shared demo account, so profile, password and deletion are locked.
          </p>
        ) : null}
      </div>
      <ProfileCard name={me.data.full_name} disabled={demo} />
      <PasswordCard disabled={demo} />
      <ExportCard />
      <DeleteCard disabled={demo} />
    </div>
  )
}

function ProfileCard({ name, disabled }: { name: string; disabled: boolean }) {
  const queryClient = useQueryClient()
  const [fullName, setFullName] = useState(name)
  const save = useMutation({
    mutationFn: async () =>
      unwrap(await api.PATCH('/api/v1/users/me', { body: { full_name: fullName } })),
    onSuccess: () => {
      toast.success('Profile saved.')
      void queryClient.invalidateQueries({ queryKey: ['me'] })
    },
    onError: (e) => toast.error(e.message),
  })
  return (
    <Card>
      <CardHeader>
        <CardTitle>Profile</CardTitle>
      </CardHeader>
      <CardContent className="flex flex-col gap-3 sm:flex-row sm:items-end">
        <div className="flex-1">
          <Field label="Full name" htmlFor="full-name">
            <Input
              id="full-name"
              value={fullName}
              disabled={disabled}
              onChange={(e) => {
                setFullName(e.target.value)
              }}
            />
          </Field>
        </div>
        <Button
          disabled={disabled || !fullName.trim() || fullName === name}
          loading={save.isPending}
          onClick={() => {
            save.mutate()
          }}
        >
          Save
        </Button>
      </CardContent>
    </Card>
  )
}

function PasswordCard({ disabled }: { disabled: boolean }) {
  const [current, setCurrent] = useState('')
  const [next, setNext] = useState('')
  const change = useMutation({
    mutationFn: async () => {
      const r = await api.POST('/api/v1/users/me/password', {
        body: { current_password: current, new_password: next },
      })
      if (!r.response.ok) unwrap(r)
    },
    onSuccess: () => {
      toast.success('Password changed. Other devices were logged out.')
      setCurrent('')
      setNext('')
    },
    onError: (e) => toast.error(e.message),
  })
  return (
    <Card>
      <CardHeader>
        <CardTitle>Password</CardTitle>
        <CardDescription>Changing it logs you out everywhere else.</CardDescription>
      </CardHeader>
      <CardContent className="flex flex-col gap-3">
        <Field label="Current password" htmlFor="current-password">
          <Input
            id="current-password"
            type="password"
            autoComplete="current-password"
            disabled={disabled}
            value={current}
            onChange={(e) => {
              setCurrent(e.target.value)
            }}
          />
        </Field>
        <Field label="New password" htmlFor="new-password" hint="At least 8 characters.">
          <Input
            id="new-password"
            type="password"
            autoComplete="new-password"
            disabled={disabled}
            value={next}
            onChange={(e) => {
              setNext(e.target.value)
            }}
          />
        </Field>
        <div className="flex justify-end">
          <Button
            disabled={disabled || !current || next.length < 8}
            loading={change.isPending}
            onClick={() => {
              change.mutate()
            }}
          >
            Change password
          </Button>
        </div>
      </CardContent>
    </Card>
  )
}

function ExportCard() {
  const download = useMutation({
    mutationFn: async () => unwrap(await api.GET('/api/v1/users/me/export')),
    onSuccess: (data) => {
      const blob = new Blob([JSON.stringify(data, null, 2)], { type: 'application/json' })
      const url = URL.createObjectURL(blob)
      const a = document.createElement('a')
      a.href = url
      a.download = 'grillme-my-data.json'
      a.click()
      URL.revokeObjectURL(url)
    },
    onError: (e) => toast.error(e.message),
  })
  return (
    <Card>
      <CardHeader>
        <CardTitle>Export my data</CardTitle>
        <CardDescription>Everything we store about you, as one JSON file.</CardDescription>
      </CardHeader>
      <CardContent>
        <Button
          variant="secondary"
          loading={download.isPending}
          onClick={() => {
            download.mutate()
          }}
        >
          <Download className="size-4" aria-hidden /> Download JSON
        </Button>
      </CardContent>
    </Card>
  )
}

function DeleteCard({ disabled }: { disabled: boolean }) {
  const queryClient = useQueryClient()
  const [typed, setTyped] = useState('')
  const remove = useMutation({
    mutationFn: async () => {
      const r = await api.DELETE('/api/v1/users/me')
      if (!r.response.ok) unwrap(r)
    },
    onSuccess: () => {
      clearTokens()
      queryClient.clear()
      // A full page load to the landing page: a client-side navigation would race the auth
      // guard, which sends signed-out users on /app to /login.
      window.location.replace('/')
    },
    onError: (e) => toast.error(e.message),
  })
  return (
    <Card className="border-danger/40">
      <CardHeader>
        <CardTitle>Delete account</CardTitle>
        <CardDescription>
          Permanently deletes your account, resumes, interviews and practice history.
        </CardDescription>
      </CardHeader>
      <CardContent>
        <ConfirmDialog
          trigger={
            <Button variant="danger" disabled={disabled}>
              <Trash2 className="size-4" aria-hidden /> Delete my account
            </Button>
          }
          title="Delete your account?"
          description="This can't be undone. Type DELETE to confirm."
          confirmLabel="Delete forever"
          danger
          confirmDisabled={typed !== 'DELETE'}
          onConfirm={() => {
            remove.mutate()
          }}
        >
          <div className="mt-4">
            <Field label="Type DELETE" htmlFor="confirm-delete">
              <Input
                id="confirm-delete"
                value={typed}
                autoComplete="off"
                onChange={(e) => {
                  setTyped(e.target.value)
                }}
              />
            </Field>
          </div>
        </ConfirmDialog>
      </CardContent>
    </Card>
  )
}
