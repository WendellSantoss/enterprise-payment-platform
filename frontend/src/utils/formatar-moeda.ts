export function formatarMoeda(valorEmCentavos: number, moeda = "BRL"): string {
  return new Intl.NumberFormat("pt-BR", {
    style: "currency",
    currency: moeda,
  }).format(valorEmCentavos / 100);
}
