const enderecoApi = import.meta.env.VITE_API_URL ?? "http://localhost:8000";
const chaveApi = import.meta.env.VITE_API_KEY ?? "dev-sandbox-key";

export async function requisicaoApi<T>(
  caminho: string,
  configuracao: RequestInit = {},
): Promise<T> {
  const resposta = await fetch(enderecoApi + caminho, {
    ...configuracao,
    headers: {
      "Content-Type": "application/json",
      "X-API-Key": chaveApi,
      ...configuracao.headers,
    },
  });

  if (!resposta.ok) {
    const detalhe = await resposta.text();
    throw new Error(detalhe || `Falha na API: HTTP ${resposta.status}`);
  }

  return resposta.json() as Promise<T>;
}
