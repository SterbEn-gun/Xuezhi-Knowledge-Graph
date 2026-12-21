import { ref } from "vue";
export function useLoad() {
  const loading = ref(false);
  const error = ref("");
  let sequence = 0;
  async function run(work: () => Promise<void>) {
    const current = ++sequence;
    loading.value = true;
    error.value = "";
    try {
      await work();
    } catch (e) {
      if (current === sequence)
        error.value = e instanceof Error ? e.message : "操作失败，请重试。";
    } finally {
      if (current === sequence) loading.value = false;
    }
  }
  return { loading, error, run };
}
