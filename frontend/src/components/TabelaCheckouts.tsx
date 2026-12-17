import type { Checkout } from "../types/checkout";
import { formatarMoeda } from "../utils/formatar-moeda";

interface Props {
  checkouts: Checkout[];
  ocupado: boolean;
  aoPagar: (id: string, resultado: "approved" | "declined") => void;
}

export function TabelaCheckouts({ checkouts, ocupado, aoPagar }: Props) {
  return (
    <article className="panel">
      <h2>Atividade recente</h2>
      <div className="table">
        <table>
          <thead><tr><th>DESCRIÇÃO</th><th>VALOR</th><th>SITUAÇÃO</th><th>AÇÕES</th></tr></thead>
          <tbody>
            {checkouts.map((checkout) => (
              <tr key={checkout.id}>
                <td>{checkout.description}<small>{checkout.id.slice(0, 8)}…</small></td>
                <td>{formatarMoeda(checkout.amount_minor, checkout.currency)}</td>
                <td><span className={"status " + checkout.status}>{checkout.status === "paid" ? "Pago" : checkout.status === "declined" ? "Recusado" : "Aberto"}</span></td>
                <td>{checkout.status === "open" ? <>
                  <button className="mini" disabled={ocupado} onClick={() => aoPagar(checkout.id, "approved")}>Aprovar</button>{" "}
                  <button className="mini danger" disabled={ocupado} onClick={() => aoPagar(checkout.id, "declined")}>Recusar</button>
                </> : "—"}</td>
              </tr>
            ))}
            {!checkouts.length && <tr><td colSpan={4}>Nenhum checkout cadastrado.</td></tr>}
          </tbody>
        </table>
      </div>
    </article>
  );
}
