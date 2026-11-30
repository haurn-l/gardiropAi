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

export async function requestJson<T>(base: string, path: string, init: RequestInit = {}): Promise<T> {
  const controller = new AbortController();
  const timeout = setTimeout(() => controller.abort(), init.body instanceof FormData ? 45000 : 10000);
  try {
    const response = await fetch(normalizeApiUrl(base) + path, {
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
      throw new Error(error?.message ?? `Sunucu işlemi tamamlayamadı (HTTP ${response.status}).`);
    }
    return response.status === 204 ? (undefined as T) : ((await response.json()) as T);
  } catch (error) {
    if (controller.signal.aborted) throw new Error('Sunucu zamanında yanıt vermedi.');
    if (
      error instanceof TypeError ||
      (error instanceof Error && error.message.startsWith('fetch failed:'))
    )
      throw new Error('Sunucuya ulaşılamadı. Wi-Fi bağlantısını kontrol et.');
    throw error;
  } finally {
    clearTimeout(timeout);
  }
}
