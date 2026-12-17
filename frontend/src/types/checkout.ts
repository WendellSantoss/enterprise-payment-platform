export type SituacaoCheckout = "open" | "paid" | "declined";

export interface Checkout {
  id: string;
  amount_minor: number;
  currency: string;
  description: string;
  status: SituacaoCheckout;
  created_at?: string;
}
