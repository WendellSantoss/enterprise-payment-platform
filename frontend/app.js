const elements = {
  loginPanel: document.querySelector("#login-panel"),
  dashboardPanel: document.querySelector("#dashboard-panel"),
  loginForm: document.querySelector("#login-form"),
  loginError: document.querySelector("#login-error"),
  logoutButton: document.querySelector("#logout-button"),
  merchantName: document.querySelector("#merchant-name"),
  refreshButton: document.querySelector("#refresh-button"),
  dashboardError: document.querySelector("#dashboard-error"),
  checkoutForm: document.querySelector("#checkout-form"),
  checkoutMessage: document.querySelector("#checkout-message"),
  checkoutList: document.querySelector("#checkout-list"),
  checkoutCount: document.querySelector("#checkout-count"),
  webhookEvents: document.querySelector("#webhook-events"),
  refreshEvents: document.querySelector("#refresh-events"),
  reconciliationForm: document.querySelector("#reconciliation-form"),
  reconciliationMessage: document.querySelector("#reconciliation-message"),
  reconciliationResults: document.querySelector("#reconciliation-results"),
  availableBalances: document.querySelector("#available-balances"),
  payoutForm: document.querySelector("#payout-form"),
  payoutAmount: document.querySelector("#payout-amount"),
  payoutCurrency: document.querySelector("#payout-currency"),
  payoutSubmit: document.querySelector("#payout-submit"),
  payoutMessage: document.querySelector("#payout-message"),
  payoutList: document.querySelector("#payout-list"),
};

let apiKey = sessionStorage.getItem("payment-api-key");

async function api(path, options = {}) {
  const headers = new Headers(options.headers || {});
  headers.set("Authorization", `Bearer ${apiKey}`);
  if (options.body) headers.set("Content-Type", "application/json");
  const response = await fetch(path, { ...options, headers });
  const body = await response.json();
  if (!response.ok) throw new Error(body.error || "Não foi possível concluir a operação.");
  return body;
}

function showLogin() {
  elements.loginPanel.hidden = false;
  elements.dashboardPanel.hidden = true;
  elements.logoutButton.hidden = true;
  elements.merchantName.textContent = "Painel do lojista";
}

function showDashboard(merchant) {
  elements.loginPanel.hidden = true;
  elements.dashboardPanel.hidden = false;
  elements.logoutButton.hidden = false;
  elements.merchantName.textContent = merchant.name;
}

function formatMoney(amountMinor, currency) {
  return new Intl.NumberFormat("pt-BR", {
    style: "currency",
    currency,
  }).format(amountMinor / 100);
}

function formatDate(value) {
  return new Intl.DateTimeFormat("pt-BR", {
    dateStyle: "short",
    timeStyle: "short",
  }).format(new Date(value));
}

function statusLabel(status) {
  return { created: "Pendente", paid: "Aprovado", failed: "Recusado" }[status] || status;
}

function renderCheckouts(checkouts) {
  elements.checkoutCount.textContent = String(checkouts.length);
  elements.checkoutList.replaceChildren();
  if (!checkouts.length) {
    const empty = document.createElement("div");
    empty.className = "empty-state";
    empty.textContent = "Nenhum checkout ainda. Crie sua primeira cobrança ao lado.";
    elements.checkoutList.append(empty);
    return;
  }

  for (const checkout of checkouts) {
    const item = document.createElement("article");
    item.className = "checkout-item";
    item.dataset.checkoutId = checkout.id;
    item.dataset.currency = checkout.currency;

    const main = document.createElement("div");
    main.className = "checkout-main";
    const description = document.createElement("div");
    description.className = "checkout-description";
    description.textContent = checkout.description || "Checkout";
    const identifier = document.createElement("div");
    identifier.className = "checkout-id";
    identifier.textContent = checkout.id;
    const date = document.createElement("div");
    date.className = "checkout-date";
    date.textContent = formatDate(checkout.created_at);
    main.append(description, identifier, date);

    const amount = document.createElement("div");
    amount.className = "checkout-amount";
    amount.textContent = formatMoney(checkout.amount_minor, checkout.currency);

    const actions = document.createElement("div");
    actions.className = "checkout-actions";
    const badge = document.createElement("span");
    badge.className = `status status-${checkout.status}`;
    badge.textContent = statusLabel(checkout.status);
    actions.append(badge);

    const buttons = document.createElement("div");
    buttons.className = "item-buttons";
    if (checkout.status === "created") {
      for (const outcome of ["approved", "declined"]) {
        const button = document.createElement("button");
        button.type = "button";
        button.className = "small-button";
        button.dataset.outcome = outcome;
        button.textContent = outcome === "approved" ? "Simular aprovação" : "Simular recusa";
        buttons.append(button);
      }
    } else if (checkout.status === "paid" && checkout.refundable_amount_minor > 0) {
      const refundButton = document.createElement("button");
      refundButton.type = "button";
      refundButton.className = "small-button";
      refundButton.dataset.refundPaymentId = checkout.payment_id;
      refundButton.dataset.refundableAmountMinor = String(checkout.refundable_amount_minor);
      refundButton.textContent = "Estornar saldo";
      buttons.append(refundButton);
    } else if (checkout.payment_id) {
      const ledgerButton = document.createElement("button");
      ledgerButton.type = "button";
      ledgerButton.className = "small-button";
      ledgerButton.dataset.ledgerId = checkout.payment_id;
      ledgerButton.textContent = "Ver ledger";
      buttons.append(ledgerButton);
    }
    actions.append(buttons);
    item.append(main, amount, actions);
    elements.checkoutList.append(item);
  }
}

function renderBalances(balances) {
  elements.availableBalances.replaceChildren();
  elements.payoutCurrency.replaceChildren();
  elements.payoutSubmit.disabled = balances.length === 0;
  if (!balances.length) {
    const empty = document.createElement("div");
    empty.className = "empty-state";
    empty.textContent = "Nenhum saldo disponível para repasse.";
    elements.availableBalances.append(empty);
    const option = document.createElement("option");
    option.value = "";
    option.textContent = "Sem saldo disponível";
    elements.payoutCurrency.append(option);
    return;
  }

  for (const balance of balances) {
    const row = document.createElement("div");
    row.className = "balance-row";
    const currency = document.createElement("span");
    currency.textContent = balance.currency;
    const amount = document.createElement("strong");
    amount.textContent = formatMoney(balance.available_minor, balance.currency);
    row.append(currency, amount);
    elements.availableBalances.append(row);

    const option = document.createElement("option");
    option.value = balance.currency;
    option.textContent = balance.currency;
    elements.payoutCurrency.append(option);
  }
}

function renderPayouts(payouts) {
  elements.payoutList.replaceChildren();
  if (!payouts.length) return;
  const heading = document.createElement("h3");
  heading.className = "payout-history-heading";
  heading.textContent = "Repasses recentes";
  elements.payoutList.append(heading);
  for (const payout of payouts) {
    const row = document.createElement("div");
    row.className = "payout-row";
    const details = document.createElement("span");
    details.textContent = `${formatMoney(payout.amount_minor, payout.currency)} · Simulado`;
    const date = document.createElement("time");
    date.dateTime = payout.created_at;
    date.textContent = formatDate(payout.created_at);
    row.append(details, date);
    elements.payoutList.append(row);
  }
}

async function refreshDashboard() {
  elements.dashboardError.textContent = "";
  const [summary, checkoutsResponse, payoutsResponse] = await Promise.all([
    api("/v1/dashboard"),
    api("/v1/checkouts?limit=25"),
    api("/v1/payouts?limit=10"),
  ]);
  document.querySelector("#metric-total").textContent = String(summary.checkouts);
  document.querySelector("#metric-paid").textContent = String(summary.by_status.paid);
  document.querySelector("#metric-pending").textContent = String(summary.by_status.created);
  document.querySelector("#metric-failed").textContent = String(summary.by_status.failed);
  document.querySelector("#metric-refunds").textContent = String(summary.refund_count);
  renderCheckouts(checkoutsResponse.checkouts);
  renderBalances(summary.available_balances);
  renderPayouts(payoutsResponse.payouts);
  await refreshWebhookEvents();
}

async function refreshWebhookEvents() {
  const { events } = await api("/v1/webhooks/events?limit=25");
  elements.webhookEvents.replaceChildren();
  if (!events.length) {
    const empty = document.createElement("div");
    empty.className = "empty-state";
    empty.textContent = "Nenhum evento pendente.";
    elements.webhookEvents.append(empty);
    return;
  }
  for (const event of events) {
    const item = document.createElement("article");
    item.className = "event-item";
    item.dataset.eventId = event.id;
    const details = document.createElement("div");
    const name = document.createElement("div");
    name.className = "event-name";
    name.textContent = event.event_type;
    const date = document.createElement("div");
    date.className = "event-date";
    date.textContent = formatDate(event.created_at);
    details.append(name, date);
    const button = document.createElement("button");
    button.type = "button";
    button.className = "small-button";
    button.dataset.ackEvent = event.id;
    button.textContent = "Confirmar";
    item.append(details, button);
    elements.webhookEvents.append(item);
  }
}

async function authenticate() {
  const merchant = await api("/v1/merchants/me");
  showDashboard(merchant);
  await refreshDashboard();
}

function parseAmount(value) {
  const normalized = value.trim().replace(",", ".");
  const match = normalized.match(/^(\d+)(?:\.(\d{1,2}))?$/);
  if (!match) throw new Error("Informe um valor válido com até duas casas decimais.");
  const minor = Number(match[1]) * 100 + Number((match[2] || "").padEnd(2, "0"));
  if (!Number.isSafeInteger(minor) || minor <= 0) {
    throw new Error("O valor deve ser maior que zero e estar dentro do limite permitido.");
  }
  return minor;
}

elements.loginForm.addEventListener("submit", async (event) => {
  event.preventDefault();
  elements.loginError.textContent = "";
  apiKey = document.querySelector("#api-key").value.trim();
  try {
    await authenticate();
    sessionStorage.setItem("payment-api-key", apiKey);
  } catch (error) {
    apiKey = null;
    showLogin();
    elements.loginError.textContent = error.message;
  }
});

elements.logoutButton.addEventListener("click", () => {
  sessionStorage.removeItem("payment-api-key");
  apiKey = null;
  showLogin();
});

elements.refreshButton.addEventListener("click", async () => {
  try {
    await refreshDashboard();
  } catch (error) {
    elements.dashboardError.textContent = error.message;
  }
});

elements.checkoutForm.addEventListener("submit", async (event) => {
  event.preventDefault();
  elements.checkoutMessage.textContent = "";
  try {
    const amountMinor = parseAmount(document.querySelector("#amount").value);
    const checkout = await api("/v1/checkouts", {
      method: "POST",
      headers: { "Idempotency-Key": crypto.randomUUID() },
      body: JSON.stringify({
        amount_minor: amountMinor,
        currency: document.querySelector("#currency").value,
        description: document.querySelector("#description").value.trim(),
      }),
    });
    elements.checkoutForm.reset();
    elements.checkoutMessage.textContent = `Checkout criado: ${checkout.id}`;
    await refreshDashboard();
  } catch (error) {
    elements.checkoutMessage.textContent = error.message;
  }
});

elements.payoutForm.addEventListener("submit", async (event) => {
  event.preventDefault();
  elements.payoutMessage.textContent = "";
  try {
    const amountMinor = parseAmount(elements.payoutAmount.value);
    const payout = await api("/v1/payouts", {
      method: "POST",
      headers: { "Idempotency-Key": crypto.randomUUID() },
      body: JSON.stringify({
        amount_minor: amountMinor,
        currency: elements.payoutCurrency.value,
      }),
    });
    elements.payoutAmount.value = "";
    elements.payoutMessage.textContent =
      `Repasse simulado: ${formatMoney(payout.amount_minor, payout.currency)}.`;
    await refreshDashboard();
  } catch (error) {
    elements.payoutMessage.textContent = error.message;
  }
});

elements.checkoutList.addEventListener("click", async (event) => {
  const button = event.target.closest("button");
  if (!button) return;
  const checkout = button.closest("[data-checkout-id]");
  try {
    if (button.dataset.outcome) {
      await api(`/v1/checkouts/${checkout.dataset.checkoutId}/payments`, {
        method: "POST",
        headers: { "Idempotency-Key": crypto.randomUUID() },
        body: JSON.stringify({ outcome: button.dataset.outcome }),
      });
      await refreshDashboard();
    } else if (button.dataset.refundPaymentId) {
      const maxAmount = (Number(button.dataset.refundableAmountMinor) / 100).toFixed(2);
      const enteredAmount = window.prompt(
        `Valor do estorno (máximo ${maxAmount} ${checkout.dataset.currency}):`,
        maxAmount,
      );
      if (enteredAmount === null) return;
      const amountMinor = parseAmount(enteredAmount);
      await api(`/v1/payments/${button.dataset.refundPaymentId}/refunds`, {
        method: "POST",
        headers: { "Idempotency-Key": crypto.randomUUID() },
        body: JSON.stringify({ amount_minor: amountMinor }),
      });
      await refreshDashboard();
    } else if (button.dataset.ledgerId) {
      const { entries } = await api(`/v1/ledger/${button.dataset.ledgerId}`);
      const output = document.createElement("pre");
      output.className = "ledger-view";
      output.textContent = JSON.stringify(entries, null, 2);
      const previous = checkout.querySelector(".ledger-view");
      if (previous) previous.remove();
      checkout.append(output);
    }
  } catch (error) {
    elements.dashboardError.textContent = error.message;
  }
});

elements.webhookEvents.addEventListener("click", async (event) => {
  const button = event.target.closest("[data-ack-event]");
  if (!button) return;
  try {
    await api(`/v1/webhooks/events/${button.dataset.ackEvent}/ack`, {
      method: "POST",
      body: JSON.stringify({}),
    });
    await refreshWebhookEvents();
  } catch (error) {
    elements.dashboardError.textContent = error.message;
  }
});

elements.refreshEvents.addEventListener("click", async () => {
  try {
    await refreshWebhookEvents();
  } catch (error) {
    elements.dashboardError.textContent = error.message;
  }
});

elements.reconciliationForm.addEventListener("submit", async (event) => {
  event.preventDefault();
  elements.reconciliationMessage.textContent = "";
  elements.reconciliationResults.hidden = true;
  try {
    const lines = document.querySelector("#statement-records").value
      .split(/\r?\n/)
      .map((line) => line.trim())
      .filter(Boolean);
    const records = lines.map((line) => {
      const [reference, amount, currency, ...extra] = line.split(",").map((part) => part.trim());
      if (extra.length || !reference || !/^\d+$/.test(amount) || !currency) {
        throw new Error("Cada linha deve ter referência, valor em centavos e moeda separados por vírgula.");
      }
      return { reference, amount_minor: Number(amount), currency: currency.toUpperCase() };
    });
    const result = await api("/v1/reconciliation/import", {
      method: "POST",
      headers: { "Idempotency-Key": crypto.randomUUID() },
      body: JSON.stringify({ records }),
    });
    const details = await api(`/v1/reconciliation/imports/${result.id}`);
    elements.reconciliationResults.textContent = JSON.stringify(details, null, 2);
    elements.reconciliationResults.hidden = false;
    elements.reconciliationMessage.textContent =
      `Conciliados: ${result.matched}; divergentes: ${result.mismatch}; ` +
      `não encontrados: ${result.unmatched}; duplicados: ${result.duplicate}.`;
  } catch (error) {
    elements.reconciliationMessage.textContent = error.message;
  }
});

if (apiKey) {
  authenticate().catch((error) => {
    sessionStorage.removeItem("payment-api-key");
    apiKey = null;
    elements.loginError.textContent = error.message;
    showLogin();
  });
} else {
  showLogin();
}
