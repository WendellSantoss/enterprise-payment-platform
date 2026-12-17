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

async function refreshDashboard() {
  elements.dashboardError.textContent = "";
  const [summary, checkoutsResponse] = await Promise.all([
    api("/v1/dashboard"),
    api("/v1/checkouts?limit=25"),
  ]);
  document.querySelector("#metric-total").textContent = String(summary.checkouts);
  document.querySelector("#metric-paid").textContent = String(summary.by_status.paid);
  document.querySelector("#metric-pending").textContent = String(summary.by_status.created);
  document.querySelector("#metric-failed").textContent = String(summary.by_status.failed);
  renderCheckouts(checkoutsResponse.checkouts);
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
