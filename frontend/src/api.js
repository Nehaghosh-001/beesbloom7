const API_BASE = import.meta.env.VITE_API_BASE || "/api";

function getErrorMessage(data, fallback) {
  const flatten = (value) => {
    if (typeof value === "string") return value;
    if (Array.isArray(value)) return value.map(flatten).filter(Boolean).join(" ");
    if (value && typeof value === "object") {
      return Object.values(value).map(flatten).filter(Boolean).join(" ");
    }
    return "";
  };
  return flatten(data?.detail || data) || fallback;
}

export async function fetchOverview() {
  const res = await fetch(`${API_BASE}/overview/`);
  if (!res.ok) throw new Error("Failed to load Bees Bloom catalogue overview");
  return res.json();
}

export async function fetchPaymentConfig() {
  const res = await fetch(`${API_BASE}/payment-config/`);
  const data = await res.json();
  if (!res.ok) {
    throw new Error(getErrorMessage(data, "Could not load UPI payment settings"));
  }
  return data;
}

export async function fetchProducts({ collection = "", q = "", minPrice = "", maxPrice = "", sort = "" } = {}) {
  const params = new URLSearchParams();
  if (collection && collection !== "all") params.set("collection", collection);
  if (q) params.set("q", q);
  if (minPrice !== "" && minPrice !== null) params.set("min_price", String(minPrice));
  if (maxPrice !== "" && maxPrice !== null) params.set("max_price", String(maxPrice));
  if (sort) params.set("sort", sort);

  const qs = params.toString();
  const res = await fetch(`${API_BASE}/products/${qs ? `?${qs}` : ""}`);
  if (!res.ok) throw new Error("Failed to load products");
  return res.json();
}

export async function createOrder(payload) {
  const res = await fetch(`${API_BASE}/orders/`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
  const data = await res.json();
  if (!res.ok) throw new Error(getErrorMessage(data, "Could not create your order"));
  return data;
}

export async function submitPaymentDetails(orderId, accessToken, formData) {
  const res = await fetch(`${API_BASE}/orders/${orderId}/payment/`, {
    method: "POST",
    headers: { "X-Payment-Token": accessToken },
    body: formData,
  });
  const data = await res.json();
  if (!res.ok) {
    throw new Error(getErrorMessage(data, "Could not submit payment details"));
  }
  return data;
}

export async function fetchPaymentStatus(orderId, accessToken) {
  const res = await fetch(`${API_BASE}/orders/${orderId}/payment/`, {
    headers: { "X-Payment-Token": accessToken },
  });
  const data = await res.json();
  if (!res.ok) {
    throw new Error(getErrorMessage(data, "Could not load payment status"));
  }
  return data;
}

export async function createInquiry(payload) {
  const res = await fetch(`${API_BASE}/inquiries/`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
  const data = await res.json();
  if (!res.ok) throw new Error(data.detail || "Could not submit inquiry");
  return data;
}
