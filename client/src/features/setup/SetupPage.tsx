import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { FileUp, Keyboard, Mic, Sparkles } from 'lucide-react'
import { useRef, useState, type DragEvent } from 'react'
import { Link, useNavigate } from 'react-router'
import { toast } from 'sonner'

import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card'
import { cn } from '@/components/ui/cn'
import { ErrorState, Skeleton } from '@/components/ui/feedback'
import { Field, Input, Textarea } from '@/components/ui/input'
import { ScoreRing } from '@/components/ui/score-ring'
import { SkillChip } from '@/components/ui/skill-chip'
import { api, unwrap, useMe, type Schemas } from '@/lib/api'
import { TYPE_NAMES } from '@/lib/format'

type SessionType = Schemas['InterviewCreate']['type']
const MAX_MB = 5

const select =
  'h-10 w-full rounded-lg border border-input bg-background px-3 text-sm disabled:opacity-50'

const FORMATS = [
  {
    value: true,
    name: 'Live voice interview',
    text: 'The interviewer talks, you answer out loud. Scores come at the end, like the real thing.',
    icon: Mic,
  },
  {
    value: false,
    name: 'Text interview',
    text: 'Read and type (or record) at your own pace, with feedback after every answer.',
    icon: Keyboard,
  },
]

export default function SetupPage() {
  const navigate = useNavigate()
  const queryClient = useQueryClient()
  const demo = useMe().data?.is_demo ?? false
  // null = "use my newest one" (the default); '' = the user chose none.
  const [chosenResume, setResumeId] = useState<string | null>(null)
  const [chosenJd, setJdId] = useState<string | null>(null)
  const [preset, setPreset] = useState<string>('sde1-product')
  const [live, setLive] = useState(true)
  const [custom, setCustom] = useState({
    type: 'technical' as NonNullable<SessionType>,
    role: 'Software Engineer',
    difficulty: 'medium' as 'easy' | 'medium' | 'hard',
    num: 5,
  })

  const resumes = useQuery({
    queryKey: ['resumes'],
    queryFn: async () =>
      unwrap(await api.GET('/api/v1/resumes', { params: { query: { limit: 50 } } })),
  })
  const jobs = useQuery({
    queryKey: ['jobs'],
    queryFn: async () =>
      unwrap(await api.GET('/api/v1/jobs', { params: { query: { limit: 50 } } })),
  })
  const presets = useQuery({
    queryKey: ['presets'],
    queryFn: async () => unwrap(await api.GET('/api/v1/interviews/presets')),
    staleTime: Infinity,
  })

  const resumeId = chosenResume ?? resumes.data?.items[0]?.id ?? ''
  const jdId = chosenJd ?? jobs.data?.items[0]?.id ?? ''

  const match = useQuery({
    queryKey: ['match', resumeId, jdId],
    enabled: Boolean(resumeId && jdId),
    queryFn: async () =>
      unwrap(await api.POST('/api/v1/matches', { body: { resume_id: resumeId, jd_id: jdId } })),
  })

  const start = useMutation({
    mutationFn: async () => {
      const body: Schemas['InterviewCreate'] =
        preset === 'custom'
          ? {
              type: custom.type,
              role: custom.role,
              difficulty: custom.difficulty,
              num_questions: custom.num,
              live,
            }
          : { preset, live }
      if (resumeId) body.resume_id = resumeId
      if (jdId) body.jd_id = jdId
      return unwrap(await api.POST('/api/v1/interviews', { body }))
    },
    onSuccess: (interview) => {
      void queryClient.invalidateQueries({ queryKey: ['interviews'] })
      void navigate(`/app/interview/${interview.id}`)
    },
    onError: (e) => toast.error(e.message),
  })

  const selectedResume = resumes.data?.items.find((r) => r.id === resumeId)

  return (
    <div className="flex flex-col gap-6">
      <div>
        <h1 className="text-2xl font-semibold">Set up your interview</h1>
        <p className="text-muted-foreground">
          Add your resume and the job you want. Both are optional, but they make the grilling
          personal.
        </p>
        {demo ? (
          <p className="bg-accent-soft text-accent mt-3 rounded-lg p-3 text-sm">
            This is a shared demo with a sample resume and job. Other visitors can see interviews
            done here, so don&apos;t share personal details.{' '}
            <Link to="/register" className="font-medium underline">
              Sign up
            </Link>{' '}
            to use your own resume.
          </p>
        ) : null}
      </div>

      <div className="grid gap-6 lg:grid-cols-2">
        <ResumeCard
          locked={demo}
          resumeId={resumeId}
          onSelect={setResumeId}
          resumes={resumes.data?.items}
          loading={resumes.isPending}
          error={resumes.error?.message}
        />
        <JobCard
          locked={demo}
          jdId={jdId}
          onSelect={setJdId}
          jobs={jobs.data?.items}
          loading={jobs.isPending}
          error={jobs.error?.message}
        />
      </div>

      {resumeId && jdId ? (
        <Card>
          <CardHeader>
            <CardTitle>Match and skill gaps</CardTitle>
            <CardDescription>How your resume lines up with this job.</CardDescription>
          </CardHeader>
          <CardContent>
            {match.isPending ? (
              <Skeleton className="h-32" />
            ) : match.isError ? (
              <ErrorState message={match.error.message} onRetry={() => void match.refetch()} />
            ) : (
              <div className="flex flex-col gap-6 sm:flex-row sm:items-center">
                <ScoreRing score={match.data.score} outOf={100} label="match" size={128} />
                <div className="flex flex-1 flex-col gap-3">
                  <div className="flex flex-wrap gap-2">
                    {match.data.matched_skills.map((s) => (
                      <SkillChip key={s} skill={s} matched />
                    ))}
                    {match.data.missing_skills.map((s) => (
                      <SkillChip key={s} skill={s} matched={false} />
                    ))}
                  </div>
                  <ul className="text-muted-foreground flex flex-col gap-1 text-sm">
                    {match.data.summary.split('\n').map((line) => (
                      <li key={line}>{line}</li>
                    ))}
                  </ul>
                </div>
              </div>
            )}
          </CardContent>
        </Card>
      ) : null}

      <Card>
        <CardHeader>
          <CardTitle>Interview style</CardTitle>
          <CardDescription>Pick a preset or build your own round.</CardDescription>
        </CardHeader>
        <CardContent className="flex flex-col gap-4">
          <div
            role="radiogroup"
            aria-label="Interview preset"
            className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3"
          >
            {presets.isPending
              ? [0, 1, 2].map((i) => <Skeleton key={i} className="h-24" />)
              : [...(presets.data ?? []), null].map((p) => {
                  const key = p?.key ?? 'custom'
                  const active = preset === key
                  return (
                    <button
                      key={key}
                      type="button"
                      role="radio"
                      aria-checked={active}
                      aria-label={p?.name ?? 'Custom round'}
                      onClick={() => {
                        setPreset(key)
                      }}
                      className={cn(
                        'flex flex-col items-start gap-1 rounded-xl border p-4 text-left transition-colors',
                        active ? 'border-accent bg-accent-soft' : 'border-border hover:bg-muted',
                      )}
                    >
                      <span className="font-medium">{p?.name ?? 'Custom round'}</span>
                      <span className="text-muted-foreground text-xs">
                        {p
                          ? `${String(p.num_questions)} questions · ${TYPE_NAMES[p.type] ?? p.type}`
                          : 'Choose type, role, difficulty and length'}
                      </span>
                      {p ? (
                        <span className="text-muted-foreground text-sm">{p.description}</span>
                      ) : null}
                    </button>
                  )
                })}
          </div>

          {preset === 'custom' ? (
            <div className="grid gap-4 sm:grid-cols-4">
              <Field label="Type" htmlFor="type">
                <select
                  id="type"
                  className={select}
                  value={custom.type}
                  onChange={(e) => {
                    setCustom({ ...custom, type: e.target.value as NonNullable<SessionType> })
                  }}
                >
                  {Object.entries(TYPE_NAMES).map(([value, label]) => (
                    <option key={value} value={value}>
                      {label}
                    </option>
                  ))}
                </select>
              </Field>
              <Field label="Role" htmlFor="role">
                <Input
                  id="role"
                  value={custom.role}
                  onChange={(e) => {
                    setCustom({ ...custom, role: e.target.value })
                  }}
                />
              </Field>
              <Field label="Difficulty" htmlFor="difficulty">
                <select
                  id="difficulty"
                  className={select}
                  value={custom.difficulty}
                  onChange={(e) => {
                    setCustom({ ...custom, difficulty: e.target.value as typeof custom.difficulty })
                  }}
                >
                  <option value="easy">Easy</option>
                  <option value="medium">Medium</option>
                  <option value="hard">Hard</option>
                </select>
              </Field>
              <Field label="Questions" htmlFor="num">
                <Input
                  id="num"
                  type="number"
                  min={1}
                  max={20}
                  value={custom.num}
                  onChange={(e) => {
                    setCustom({ ...custom, num: Math.max(1, Math.min(20, Number(e.target.value))) })
                  }}
                />
              </Field>
              {custom.type === 'deep_dive' && !selectedResume?.parsed.projects ? (
                <p className="text-warning text-sm sm:col-span-4">
                  Project deep-dive needs a resume with at least one project.
                </p>
              ) : null}
            </div>
          ) : null}

          <div
            role="radiogroup"
            aria-label="Interview format"
            className="border-border grid gap-3 border-t pt-4 sm:grid-cols-2"
          >
            {FORMATS.map(({ value, name, text, icon: Icon }) => (
              <button
                key={name}
                type="button"
                role="radio"
                aria-checked={live === value}
                aria-label={name}
                onClick={() => {
                  setLive(value)
                }}
                className={cn(
                  'flex items-start gap-3 rounded-xl border p-4 text-left transition-colors',
                  live === value ? 'border-accent bg-accent-soft' : 'border-border hover:bg-muted',
                )}
              >
                <Icon className="text-accent mt-0.5 size-5 shrink-0" aria-hidden />
                <span>
                  <span className="block font-medium">{name}</span>
                  <span className="text-muted-foreground text-sm">{text}</span>
                </span>
              </button>
            ))}
          </div>

          <div className="flex justify-end">
            <Button
              size="lg"
              loading={start.isPending}
              onClick={() => {
                start.mutate()
              }}
            >
              <Sparkles className="size-5" aria-hidden /> Start interview
            </Button>
          </div>
        </CardContent>
      </Card>
    </div>
  )
}

// --- resume -------------------------------------------------------------------------------

function ResumeCard({
  locked,
  resumeId,
  onSelect,
  resumes,
  loading,
  error,
}: {
  locked: boolean // the shared demo can't take uploads
  resumeId: string
  onSelect: (id: string) => void
  resumes: Schemas['ResumeOut'][] | undefined
  loading: boolean
  error?: string
}) {
  const queryClient = useQueryClient()
  const inputRef = useRef<HTMLInputElement>(null)
  const [dragging, setDragging] = useState(false)

  const upload = useMutation({
    mutationFn: async (file: File) => {
      const form = new FormData()
      form.append('file', file)
      return unwrap(
        await api.POST('/api/v1/resumes', {
          body: form as unknown as { file: string },
          bodySerializer: (b) => b as unknown as FormData,
        }),
      )
    },
    onSuccess: (resume) => {
      toast.success('Resume uploaded and parsed.')
      void queryClient.invalidateQueries({ queryKey: ['resumes'] })
      onSelect(resume.id)
    },
    onError: (e) => toast.error(e.message),
  })

  function pick(file: File | undefined) {
    if (!file) return
    if (file.size > MAX_MB * 1024 * 1024) {
      toast.error(`That file is over ${String(MAX_MB)} MB.`)
      return
    }
    upload.mutate(file)
  }

  function onDrop(e: DragEvent) {
    e.preventDefault()
    setDragging(false)
    pick(e.dataTransfer.files[0])
  }

  const selected = resumes?.find((r) => r.id === resumeId)
  const skills = (selected?.parsed.skills as string[] | undefined) ?? []
  const projects = (selected?.parsed.projects as { name: string }[] | undefined) ?? []

  return (
    <Card>
      <CardHeader>
        <CardTitle>1. Your resume</CardTitle>
        <CardDescription>
          {locked
            ? 'The sample resume used in this demo.'
            : `PDF or DOCX, up to ${MAX_MB} MB. We keep the text, not the file.`}
        </CardDescription>
      </CardHeader>
      <CardContent className="flex flex-col gap-4">
        {locked ? null : (
          <div
            role="button"
            tabIndex={0}
            onClick={() => inputRef.current?.click()}
            onKeyDown={(e) => {
              if (e.key === 'Enter' || e.key === ' ') inputRef.current?.click()
            }}
            onDragOver={(e) => {
              e.preventDefault()
              setDragging(true)
            }}
            onDragLeave={() => {
              setDragging(false)
            }}
            onDrop={onDrop}
            className={cn(
              'flex cursor-pointer flex-col items-center gap-2 rounded-xl border-2 border-dashed p-6 text-center transition-colors',
              dragging ? 'border-accent bg-accent-soft' : 'border-border hover:bg-muted',
            )}
            aria-label="Upload resume"
          >
            <FileUp className="text-muted-foreground size-6" aria-hidden />
            <p className="text-sm">
              {upload.isPending
                ? 'Reading your resume…'
                : 'Drop your resume here, or click to choose'}
            </p>
            <input
              ref={inputRef}
              type="file"
              accept=".pdf,.docx,application/pdf,application/vnd.openxmlformats-officedocument.wordprocessingml.document"
              className="hidden"
              data-testid="resume-input"
              onChange={(e) => {
                pick(e.target.files?.[0])
                e.target.value = ''
              }}
            />
          </div>
        )}

        {loading ? (
          <Skeleton className="h-10" />
        ) : error ? (
          <ErrorState message={error} />
        ) : resumes && resumes.length > 0 ? (
          <Field label="Use resume" htmlFor="resume">
            <select
              id="resume"
              className={select}
              value={resumeId}
              onChange={(e) => {
                onSelect(e.target.value)
              }}
            >
              <option value="">No resume</option>
              {resumes.map((r) => (
                <option key={r.id} value={r.id}>
                  {r.file_name}
                </option>
              ))}
            </select>
          </Field>
        ) : null}

        {selected ? (
          <div className="flex flex-col gap-2 text-sm">
            <div className="flex flex-wrap gap-1.5">
              {skills.slice(0, 16).map((s) => (
                <Badge key={s}>{s}</Badge>
              ))}
            </div>
            {projects.length ? (
              <p className="text-muted-foreground">
                Projects we'll grill you on: {projects.map((p) => p.name).join(', ')}
              </p>
            ) : null}
          </div>
        ) : null}
      </CardContent>
    </Card>
  )
}

// --- job description ----------------------------------------------------------------------

function JobCard({
  locked,
  jdId,
  onSelect,
  jobs,
  loading,
  error,
}: {
  locked: boolean
  jdId: string
  onSelect: (id: string) => void
  jobs: Schemas['JobOut'][] | undefined
  loading: boolean
  error?: string
}) {
  const queryClient = useQueryClient()
  const [text, setText] = useState('')
  const [company, setCompany] = useState('')

  const create = useMutation({
    mutationFn: async () =>
      unwrap(await api.POST('/api/v1/jobs', { body: { text, company: company || null } })),
    onSuccess: (job) => {
      toast.success('Job description saved.')
      setText('')
      setCompany('')
      void queryClient.invalidateQueries({ queryKey: ['jobs'] })
      onSelect(job.id)
    },
    onError: (e) => toast.error(e.message),
  })

  return (
    <Card>
      <CardHeader>
        <CardTitle>2. The job</CardTitle>
        <CardDescription>
          {locked
            ? 'The sample job used in this demo.'
            : 'Paste the job description (at least 50 characters).'}
        </CardDescription>
      </CardHeader>
      <CardContent className="flex flex-col gap-4">
        {locked ? null : (
          <>
            <Field label="Job description" htmlFor="jd">
              <Textarea
                id="jd"
                value={text}
                maxLength={15000}
                placeholder="Backend Engineer. Requirements: Python, FastAPI, PostgreSQL…"
                onChange={(e) => {
                  setText(e.target.value)
                }}
              />
            </Field>
            <div className="flex flex-col gap-3 sm:flex-row sm:items-end">
              <div className="flex-1">
                <Field label="Company (optional)" htmlFor="company">
                  <Input
                    id="company"
                    value={company}
                    onChange={(e) => {
                      setCompany(e.target.value)
                    }}
                  />
                </Field>
              </div>
              <Button
                variant="secondary"
                disabled={text.trim().length < 50}
                loading={create.isPending}
                onClick={() => {
                  create.mutate()
                }}
              >
                Save job
              </Button>
            </div>
          </>
        )}

        {loading ? (
          <Skeleton className="h-10" />
        ) : error ? (
          <ErrorState message={error} />
        ) : jobs && jobs.length > 0 ? (
          <Field label="Use job" htmlFor="job">
            <select
              id="job"
              className={select}
              value={jdId}
              onChange={(e) => {
                onSelect(e.target.value)
              }}
            >
              <option value="">No job description</option>
              {jobs.map((j) => (
                <option key={j.id} value={j.id}>
                  {j.title}
                  {j.company ? ` · ${j.company}` : ''}
                </option>
              ))}
            </select>
          </Field>
        ) : null}
      </CardContent>
    </Card>
  )
}
