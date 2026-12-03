/** Small display helpers shared by many screens. */

export const TOPIC_NAMES: Record<string, string> = {
  dsa: 'Data structures & algorithms',
  dbms: 'Databases',
  os: 'Operating systems',
  cn: 'Computer networks',
  oop: 'Object-oriented programming',
  python: 'Python',
  'javascript-web': 'JavaScript & web',
  'ml-basics': 'Machine learning',
  'system-design': 'System design',
  'hr-behavioural': 'Behavioural (STAR)',
  projects: 'Your projects',
  general: 'General',
}

export function topicName(topic: string): string {
  return TOPIC_NAMES[topic] ?? topic
}

export const TYPE_NAMES: Record<string, string> = {
  technical: 'Technical',
  hr: 'HR',
  mixed: 'Mixed',
  deep_dive: 'Project deep-dive',
}

/** Tone for a score: 0-10 scale by default, or 0-100 for match scores. */
export function scoreTone(score: number, outOf = 10): 'good' | 'ok' | 'weak' {
  const ratio = score / outOf
  if (ratio >= 0.7) return 'good'
  if (ratio >= 0.5) return 'ok'
  return 'weak'
}

export function formatDate(iso: string): string {
  return new Date(iso).toLocaleDateString(undefined, {
    day: 'numeric',
    month: 'short',
    year: 'numeric',
  })
}

export function formatSeconds(total: number): string {
  const m = Math.floor(total / 60)
  const s = total % 60
  return `${m}:${s.toString().padStart(2, '0')}`
}

/** The AI often writes "• item" lines, which Markdown joins into one paragraph. */
export function bulletsToMarkdown(text: string): string {
  return text.replace(/^ *• */gm, '- ')
}
