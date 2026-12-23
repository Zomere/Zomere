import { ref, shallowRef } from 'vue'
// Request sequence guards against stale responses when combined filters change quickly.
export function useResource<T>(fetcher: () => Promise<T>) {
  const data = shallowRef<T | null>(null)
  const loading = ref(false)
  const error = ref('')
  let sequence = 0
  async function load() {
    const current = ++sequence; loading.value = true; error.value = ''
    try { const result = await fetcher(); if(current === sequence) data.value = result }
    catch (e) { if(current === sequence) { data.value = null; error.value = e instanceof Error ? e.message : '加载失败' } }
    finally { if(current === sequence) loading.value = false }
  }
  return { data, loading, error, load }
}
