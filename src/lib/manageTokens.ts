// Until user accounts exist, owning a channel = holding its manage token.
// Kept per browser; the studio shows it so the owner can move to another device.
const KEY = 'arenahub.manageTokens'

function readAll(): Record<string, string> {
  try {
    return JSON.parse(localStorage.getItem(KEY) ?? '{}') as Record<string, string>
  } catch {
    return {}
  }
}

function writeAll(v: Record<string, string>) {
  try {
    localStorage.setItem(KEY, JSON.stringify(v))
  } catch {
    /* storage blocked: token lives only for this page view */
  }
}

const memory: Record<string, string> = {}

export const manageTokens = {
  get: (slug: string): string | undefined => memory[slug] ?? readAll()[slug],
  set: (slug: string, token: string) => {
    memory[slug] = token
    writeAll({ ...readAll(), [slug]: token })
  },
  remove: (slug: string) => {
    delete memory[slug]
    const all = readAll()
    delete all[slug]
    writeAll(all)
  },
}
