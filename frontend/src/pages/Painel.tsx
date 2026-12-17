import { useCallback, useEffect, useState } from "react";
import { ShieldCheck } from "lucide-react";

import { BarraLateral } from "../components/BarraLateral";
import { CabecalhoPainel } from "../components/CabecalhoPainel";
import { CartaoIndicador } from "../components/CartaoIndicador";
import { FormularioCheckout } from "../components/FormularioCheckout";
import { TabelaCheckouts } from "../components/TabelaCheckouts";
import { requisicaoApi } from "../services/api";
import type { Checkout } from "../types/checkout";
import { formatarMoeda } from "../utils/formatar-moeda";

export default function Painel() {
  const [checkouts, setCheckouts] = useState<Checkout[]>([]);
  const [valor, setValor] = useState("12990");
  const [descricao, setDescricao] = useState("Pedido de demonstração");
  const [mensagem, setMensagem] = useState("Conectando à API...");
  const [ocupado, setOcupado] = useState(false);

  const carregarCheckouts = useCallback(async () => {
    try {
      setCheckouts(await requisicaoApi<Checkout[]>("/api/v1/checkouts"));
      setMensagem("API conectada");
    } catch (erro) {
      setMensagem(erro instanceof Error ? erro.message : "Falha de conexão");
    }
  }, []);

  useEffect(() => { void carregarCheckouts(); }, [carregarCheckouts]);

  async function criarCheckout() {
    setOcupado(true);
    try {
      await requisicaoApi("/api/v1/checkouts", {
        method: "POST",
        body: JSON.stringify({
          amount_minor: Number(valor),
          currency: "BRL",
          description: descricao,
        }),
      });
      await carregarCheckouts();
    } catch (erro) {
      setMensagem(erro instanceof Error ? erro.message : "Falha ao criar checkout");
    } finally {
      setOcupado(false);
    }
  }

  async function simularPagamento(id: string, resultado: "approved" | "declined") {
    setOcupado(true);
    try {
      await requisicaoApi(`/api/v1/checkouts/${id}/payments`, {
        method: "POST",
        body: JSON.stringify({ outcome: resultado }),
      });
      await carregarCheckouts();
    } catch (erro) {
      setMensagem(erro instanceof Error ? erro.message : "Falha no pagamento");
    } finally {
      setOcupado(false);
    }
  }

  const volumeTotal = checkouts.reduce((soma, item) => soma + item.amount_minor, 0);
  const volumeAprovado = checkouts
    .filter((item) => item.status === "paid")
    .reduce((soma, item) => soma + item.amount_minor, 0);

  return (
    <main className="layout">
      <BarraLateral />
      <section>
        <CabecalhoPainel aoAtualizar={() => void carregarCheckouts()} />
        <div className="warning">
          <ShieldCheck size={18} />
          <b>Ambiente de demonstração:</b> nenhum pagamento real é processado.
        </div>
        <div className="stats">
          <CartaoIndicador titulo="Volume de checkouts" valor={formatarMoeda(volumeTotal)} />
          <CartaoIndicador titulo="Pagamentos aprovados" valor={formatarMoeda(volumeAprovado)} />
          <CartaoIndicador titulo="Total de checkouts" valor={String(checkouts.length)} />
        </div>
        <FormularioCheckout
          valor={valor}
          descricao={descricao}
          ocupado={ocupado}
          aoMudarValor={setValor}
          aoMudarDescricao={setDescricao}
          aoCriar={() => void criarCheckout()}
        />
        <TabelaCheckouts checkouts={checkouts} ocupado={ocupado} aoPagar={simularPagamento} />
        <footer>{mensagem} · Plataforma de Pagamentos Corporativos 2.4</footer>
      </section>
    </main>
  );
}
