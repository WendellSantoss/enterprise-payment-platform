interface Props {
  valor: string;
  descricao: string;
  ocupado: boolean;
  aoMudarValor: (valor: string) => void;
  aoMudarDescricao: (descricao: string) => void;
  aoCriar: () => void;
}

export function FormularioCheckout(props: Props) {
  return (
    <article className="panel">
      <h2>Criar checkout</h2>
      <div className="form">
        <label>Valor em centavos
          <input type="number" min="1" value={props.valor}
            onChange={(evento) => props.aoMudarValor(evento.target.value)} />
        </label>
        <label>Descrição
          <input value={props.descricao} maxLength={255}
            onChange={(evento) => props.aoMudarDescricao(evento.target.value)} />
        </label>
        <button disabled={props.ocupado || Number(props.valor) <= 0 || !props.descricao.trim()}
          onClick={props.aoCriar}>Criar checkout</button>
      </div>
    </article>
  );
}
