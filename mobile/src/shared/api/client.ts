export function normalizeApiUrl(raw: string) {
  const url = new URL(raw);
  if (
    !['https:', 'http:'].includes(url.protocol) ||
    url.username ||
    url.password ||
    url.search ||
    url.hash ||
    url.pathname !== '/'
  )
    throw new Error('Sunucu adresini IP ve port ile gir.');
  return url.origin;
}

export type ApiRequest = RequestInit & { timeoutMs?: number };

export class ApiError extends Error {
  constructor(public readonly status: number | null, message: string) {
    super(message);
  }
}

export function canRetryRequest(error: unknown) {
  return error instanceof ApiError && (error.status === null || error.status >= 500);
}

export async function requestJson<T>(base: string, path: string, options: ApiRequest = {}): Promise<T> {
  const url = normalizeApiUrl(base) + path;
  const { timeoutMs = options.body instanceof FormData ? 45000 : 10000, signal, ...init } = options;
  const controller = new AbortController();
  const cancel = () => controller.abort();
  signal?.addEventListener('abort', cancel, { once: true });
  if (signal?.aborted) cancel();
  const timeout = setTimeout(cancel, timeoutMs);
  try {
    const response = await fetch(url, {
      ...init,
      signal: controller.signal,
      headers: {
        Accept: 'application/json',
        ...(typeof init.body === 'string' ? { 'Content-Type': 'application/json' } : {}),
        ...init.headers,
      },
    });
    if (!response.ok) {
      const error = await response.json().catch(() => null);
      throw new ApiError(response.status, error?.message ?? `Sunucu işlemi tamamlayamadı (HTTP ${response.status}).`);
    }
    return response.status === 204 ? (undefined as T) : ((await response.json()) as T);
  } catch (error) {
    if (signal?.aborted) throw error;
    if (controller.signal.aborted) throw new ApiError(null, 'Sunucu zamanında yanıt vermedi.');
    if (
      error instanceof TypeError ||
      error instanceof SyntaxError ||
      (error instanceof Error && error.message.startsWith('fetch failed:'))
    )
      throw new ApiError(null, 'Sunucudan geçerli yanıt alınamadı. Bağlantıyı kontrol et.');
    throw error;
  } finally {
    clearTimeout(timeout);
    signal?.removeEventListener('abort', cancel);
  }
}
