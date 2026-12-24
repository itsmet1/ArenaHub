import { useEffect, useState } from 'react'
import { aiApi } from '@/lib/api'

// Asked once per page load: a server doesn't switch its assistant on or off while people browse.
let answer: Promise<boolean> | null = null

/** Whether this server offers the AI assistant. null while asking, or when nobody is signed in. */
export function useAiEnabled(signedIn: boolean): boolean | null {
  const [enabled, setEnabled] = useState<boolean | null>(null)
  useEffect(() => {
    if (!signedIn) {
      setEnabled(null)
      return
    }
    let active = true
    answer ??= aiApi.status().then((s) => s.enabled)
    answer.then(
      (value) => active && setEnabled(value),
      () => {
        answer = null // ask again next time
        if (active) setEnabled(false)
      },
    )
    return () => {
      active = false
    }
  }, [signedIn])
  return enabled
}
