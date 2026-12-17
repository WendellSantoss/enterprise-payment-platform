interface Props {
  titulo: string;
  valor: string;
}

export function CartaoIndicador({ titulo, valor }: Props) {
  return <article><p>{titulo}</p><strong>{valor}</strong></article>;
}
