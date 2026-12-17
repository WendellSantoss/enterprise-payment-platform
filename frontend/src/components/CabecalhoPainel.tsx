import { RefreshCw } from "lucide-react";

interface Props {
  aoAtualizar: () => void;
}

export function CabecalhoPainel({ aoAtualizar }: Props) {
  return (
    <header>
      <div>
        <p className="muted">PAINEL FINANCEIRO</p>
        <h1>Visão geral</h1>
        <p className="muted">Acompanhe a atividade da plataforma.</p>
      </div>
      <button onClick={aoAtualizar}><RefreshCw size={16} />Atualizar</button>
    </header>
  );
}
