import { Activity, CreditCard, ShieldCheck, Wallet } from "lucide-react";

export function BarraLateral() {
  return (
    <aside>
      <div className="logo"><Wallet /> nex<span>pay</span></div>
      <p className="muted">ESPAÇO DE TRABALHO</p>
      <b>LOJISTA DE DEMONSTRAÇÃO</b>
      <nav>
        <a className="selected"><Activity />Visão geral</a>
        <a><CreditCard />Pagamentos</a>
        <a><ShieldCheck />Segurança</a>
      </nav>
      <small>Ambiente de demonstração</small>
    </aside>
  );
}
