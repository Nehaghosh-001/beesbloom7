import React, { useEffect, useMemo, useState } from "react";
import QRCode from "qrcode";
import {
  BadgeCheck,
  ChevronRight,
  Clock3,
  MapPin,
  MessageCircle,
  Minus,
  Plus,
  Search,
  Share2,
  ShoppingBag,
  X,
} from "lucide-react";
import {
  createInquiry,
  createOrder,
  fetchPaymentConfig,
  fetchPaymentStatus,
  fetchOverview,
  fetchProducts,
  submitPaymentDetails,
} from "./api";

const money = (value) => `₹${Number(value).toLocaleString("en-IN")}`;
const BRAND_LOGO = "/brand-logo.png";
const FRAGRANCES = [
  "Mogra",
  "Rose",
  "Orange",
  "Lemon",
  "Sandalwood",
  "Apple Cinnamon",
  "Almond",
  "Citrus Burst",
  "Lavender",
  "Vanilla",
  "Lilly",
  "Citronella",
  "Kashmiri Touch",
  "Temptation",
  "Jasmine",
  "White Rose",
  "White Sandalwood",
];
const FIXED_FRAGRANCE_COLLECTIONS = new Set([
  "flower-candles",
  "coffee",
  "cake-and-cream",
  "wax-melts",
]);

function needsFragrance(product) {
  return !product.collections.some((collection) =>
    FIXED_FRAGRANCE_COLLECTIONS.has(collection.slug),
  );
}

export default function App() {
  const [overview, setOverview] = useState(null);
  const [products, setProducts] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [paymentConfig, setPaymentConfig] = useState(null);
  const [activeCollection, setActiveCollection] = useState(null);
  const [query, setQuery] = useState("");
  const [cart, setCart] = useState([]);
  const [fragrances, setFragrances] = useState({});
  const [cartOpen, setCartOpen] = useState(false);
  const [customOpen, setCustomOpen] = useState(false);
  const [notice, setNotice] = useState("");
  const [checkoutError, setCheckoutError] = useState("");
  const [checkingOut, setCheckingOut] = useState(false);
  const [paymentOrder, setPaymentOrder] = useState(null);
  const [paymentStatus, setPaymentStatus] = useState(null);
  const [submittingReceipt, setSubmittingReceipt] = useState(false);
  const [receiptError, setReceiptError] = useState("");

  useEffect(() => {
    Promise.all([fetchOverview(), fetchProducts()])
      .then(([data, catalogue]) => {
        setOverview(data);
        setProducts(catalogue);
      })
      .catch((err) => setError(err.message))
      .finally(() => setLoading(false));
  }, []);

  useEffect(() => {
    fetchPaymentConfig()
      .then(setPaymentConfig)
      .catch((err) =>
        setPaymentConfig({ enabled: false, error: err.message }),
      );
  }, []);

  useEffect(() => {
    if (!notice) return undefined;
    const timer = window.setTimeout(() => setNotice(""), 2600);
    return () => window.clearTimeout(timer);
  }, [notice]);

  useEffect(() => {
    if (
      !paymentOrder ||
      paymentStatus?.submission_status !== "submitted"
    ) {
      return undefined;
    }

    let active = true;
    const timer = window.setInterval(async () => {
      try {
        const latest = await fetchPaymentStatus(
          paymentOrder.order.id,
          paymentOrder.payment_access_token,
        );
        if (!active) return;
        setPaymentStatus(latest);
        setReceiptError("");
        if (latest.payment_status === "paid") {
          setCart([]);
          setFragrances({});
          setNotice("Payment confirmed by Bees Bloom");
        }
      } catch (err) {
        if (active) setReceiptError(err.message);
      }
    }, 5000);

    return () => {
      active = false;
      window.clearInterval(timer);
    };
  }, [paymentOrder, paymentStatus?.submission_status]);

  const filteredProducts = useMemo(() => {
    const needle = query.trim().toLowerCase();
    return products.filter((product) => {
      const inCollection =
        !activeCollection ||
        product.collections.some((item) => item.slug === activeCollection.slug);
      const matchesSearch =
        !needle ||
        product.name.toLowerCase().includes(needle) ||
        product.description?.toLowerCase().includes(needle);
      return inCollection && matchesSearch;
    });
  }, [activeCollection, products, query]);

  const cartCount = cart.reduce((sum, item) => sum + item.quantity, 0);
  const cartSubtotal = cart.reduce(
    (sum, item) => sum + Number(item.price) * item.quantity,
    0,
  );
  const featuredProducts = (overview?.featured_products ?? []).filter((product) =>
    filteredProducts.some((item) => item.id === product.id),
  );
  const uncategorizedProducts = filteredProducts.filter(
    (product) => product.collections.length === 0,
  );

  function addToCart(product) {
    setCart((current) => {
      const found = current.find((item) => item.id === product.id);
      if (found) {
        return current.map((item) =>
          item.id === product.id
            ? { ...item, quantity: item.quantity + 1 }
            : item,
        );
      }
      return [...current, { ...product, quantity: 1 }];
    });
    setNotice(`${product.name} added to your cart`);
  }

  function changeQuantity(productId, delta) {
    setCart((current) =>
      current
        .map((item) =>
          item.id === productId
            ? { ...item, quantity: item.quantity + delta }
            : item,
        )
        .filter((item) => item.quantity > 0),
    );
  }

  async function submitOrder(event) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    setCheckoutError("");
    setCheckingOut(true);
    try {
      const result = await createOrder({
        customer_name: form.get("name"),
        customer_email: form.get("email"),
        customer_phone: form.get("phone"),
        delivery_method: form.get("delivery_method"),
        delivery_address: form.get("delivery_address"),
        notes: form.get("notes"),
        items: cart.map((item) => ({
          product_id: item.id,
          quantity: item.quantity,
          custom_preference: fragrances[item.id] || "",
        })),
      });
      setPaymentOrder(result);
      setPaymentStatus({
        payment_status: result.order.payment_status,
        submission_status: "awaiting_payment",
        rejection_reason: "",
      });
      setReceiptError("");
    } catch (err) {
      setCheckoutError(err.message);
    } finally {
      setCheckingOut(false);
    }
  }

  async function submitReceipt(event) {
    event.preventDefault();
    if (!paymentOrder) return;
    setSubmittingReceipt(true);
    setReceiptError("");
    try {
      const result = await submitPaymentDetails(
        paymentOrder.order.id,
        paymentOrder.payment_access_token,
        new FormData(event.currentTarget),
      );
      setPaymentStatus(result);
    } catch (err) {
      setReceiptError(err.message);
    } finally {
      setSubmittingReceipt(false);
    }
  }

  async function submitInquiry(event) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    try {
      const result = await createInquiry({
        name: form.get("name"),
        phone: form.get("phone"),
        occasion: form.get("occasion"),
        message: form.get("message"),
      });
      window.open(result.whatsapp_url, "_blank", "noopener,noreferrer");
      setCustomOpen(false);
      setNotice("Your custom inquiry is ready on WhatsApp");
    } catch (err) {
      setError(err.message);
    }
  }

  if (loading) {
    return (
      <main className="app-shell">
        <div className="loading-state">
          <div className="loading-flower">✿</div>
          <p>Loading Bees Bloom…</p>
        </div>
      </main>
    );
  }

  if (error && !overview) {
    return (
      <main className="app-shell">
        <div className="loading-state">
          <p>{error}</p>
        </div>
      </main>
    );
  }

  return (
    <main className="app-shell">
      <header className="mobile-header">
        <div className="brand-mark" aria-hidden="true">
          <img src={BRAND_LOGO} alt="" />
        </div>
        <div className="header-title">
          <strong>{overview.business.name}</strong>
          <span>Handmade candles · {overview.total_products} products</span>
        </div>
        <button
          className="icon-button header-search"
          type="button"
          aria-label="Search products"
          onClick={() => document.querySelector(".search-box input")?.focus()}
        >
          <Search size={20} />
        </button>
        <button
          className="icon-button header-share"
          type="button"
          aria-label="Share Bees Bloom"
          onClick={() =>
            window.open(
              `https://wa.me/?text=${encodeURIComponent(`${overview.business.name} — ${overview.business.tagline}`)}`,
              "_blank",
              "noopener,noreferrer",
            )
          }
        >
          <Share2 size={19} />
        </button>
        <button
          className="icon-button header-cart"
          type="button"
          aria-label="Open cart"
          onClick={() => setCartOpen(true)}
        >
          <ShoppingBag size={20} />
          {cartCount > 0 && <span className="cart-count">{cartCount}</span>}
        </button>
      </header>

      <nav className="collection-nav" aria-label="Product collections">
        <button
          className={!activeCollection ? "active" : ""}
          type="button"
          onClick={() => setActiveCollection(null)}
        >
          All
        </button>
        {overview.collections.map((collection) => (
          <button
            className={activeCollection?.id === collection.id ? "active" : ""}
            type="button"
            key={collection.id}
            onClick={() => {
              setActiveCollection(collection);
              setQuery("");
              window.scrollTo({ top: 0, behavior: "smooth" });
            }}
          >
            {collection.name}
          </button>
        ))}
        <button
          className="custom-order-link"
          type="button"
          onClick={() => setCustomOpen(true)}
        >
          Custom orders
        </button>
      </nav>

      <section className="catalogue-page">
        <label className="search-box">
          <Search size={18} />
          <input
            value={query}
            onChange={(event) => setQuery(event.target.value)}
            placeholder="Search candles, fragrances, and more"
          />
          {query && (
            <button type="button" aria-label="Clear search" onClick={() => setQuery("")}>
              <X size={16} />
            </button>
          )}
        </label>

        {!activeCollection && !query && (
          <section className="business-profile">
            <div className="profile-banner" />
            <div className="profile-content">
              <div className="profile-mark">
                <img src={BRAND_LOGO} alt="" />
              </div>
              <div className="profile-details">
                <h1>
                  {overview.business.name} <BadgeCheck size={19} />
                </h1>
                <p>{overview.business.tagline}</p>
                <div className="profile-actions">
                  <a
                    className="profile-button primary"
                    href={`https://wa.me/${overview.business.whatsapp_number}`}
                    target="_blank"
                    rel="noreferrer"
                  >
                    <MessageCircle size={17} /> Message us
                  </a>
                  <button
                    className="profile-button"
                    type="button"
                    onClick={() => setCustomOpen(true)}
                  >
                    Custom order
                  </button>
                  <button
                    className="profile-button"
                    type="button"
                    onClick={() =>
                      window.open(
                        `https://wa.me/?text=${encodeURIComponent(`${overview.business.name} — ${overview.business.tagline}`)}`,
                        "_blank",
                        "noopener,noreferrer",
                      )
                    }
                  >
                    <Share2 size={16} /> Share
                  </button>
                </div>
                <div className="profile-meta">
                  <span><ShoppingBag size={16} /> Handmade candles</span>
                  <span><Clock3 size={16} /> Made with care</span>
                  <span><MapPin size={16} /> India</span>
                </div>
              </div>
            </div>
          </section>
        )}

        {query ? (
          <section className="catalog-section">
            <SectionHeading
              title="Search results"
              subtitle={`${filteredProducts.length} products`}
            />
            <ProductList
              products={filteredProducts}
              onAdd={addToCart}
              emptyText="No matching candles found"
            />
          </section>
        ) : activeCollection ? (
          <section className="catalog-section">
            <SectionHeading
              title={activeCollection.name}
              subtitle={activeCollection.tagline || `${filteredProducts.length} handmade favourites`}
            />
            <ProductList
              products={filteredProducts}
              onAdd={addToCart}
              emptyText="No products in this collection"
            />
          </section>
        ) : (
          <>
            {featuredProducts.length > 0 && (
              <section className="catalog-section">
                <SectionHeading
                  title="Most loved"
                  subtitle="A few Bees Bloom favourites to make your day"
                />
                <ProductList products={featuredProducts} onAdd={addToCart} />
              </section>
            )}
            {overview.collections.map((collection) => {
              const collectionProducts = filteredProducts.filter((product) =>
                product.collections.some((item) => item.slug === collection.slug),
              );
              return (
                <section className="catalog-section" key={collection.id}>
                  <SectionHeading
                    title={collection.name}
                    subtitle={collection.tagline || `${collection.product_count} handmade designs`}
                    onSeeAll={() => setActiveCollection(collection)}
                  />
                  <ProductList
                    products={collectionProducts}
                    onAdd={addToCart}
                    emptyText="More handmade favourites coming soon"
                  />
                </section>
              );
            })}
            {uncategorizedProducts.length > 0 && (
              <section className="catalog-section">
                <SectionHeading title="More to explore" subtitle="Every Bees Bloom favourite" />
                <ProductList products={uncategorizedProducts} onAdd={addToCart} />
              </section>
            )}
          </>
        )}
      </section>

      {cartOpen && (
        <CartDrawer
          items={cart}
          subtotal={cartSubtotal}
          fragrances={fragrances}
          onFragrance={(productId, fragrance) =>
            setFragrances((current) => ({ ...current, [productId]: fragrance }))
          }
          onClose={() => setCartOpen(false)}
          onQuantity={changeQuantity}
          onSubmit={submitOrder}
          checkoutError={checkoutError}
          checkingOut={checkingOut}
          paymentConfig={paymentConfig}
          paymentOrder={paymentOrder}
          paymentStatus={paymentStatus}
          whatsappNumber={overview?.business?.whatsapp_number}
          receiptError={receiptError}
          submittingReceipt={submittingReceipt}
          onSubmitReceipt={submitReceipt}
        />
      )}

      {customOpen && (
        <CustomDrawer onClose={() => setCustomOpen(false)} onSubmit={submitInquiry} />
      )}

      {notice && <div className="toast">{notice}</div>}
    </main>
  );
}

function SectionHeading({ title, subtitle, onSeeAll }) {
  return (
    <div className="section-heading">
      <div>
        <h2>{title}</h2>
        {subtitle && <p>{subtitle}</p>}
      </div>
      {onSeeAll && (
        <button type="button" onClick={onSeeAll}>
          See all <ChevronRight size={17} />
        </button>
      )}
    </div>
  );
}

function ProductList({ products, onAdd, emptyText = "No products to show" }) {
  if (!products.length) {
    return (
      <div className="empty-state">
        <span>✿</span>
        <p>{emptyText}</p>
      </div>
    );
  }

  return (
    <div className="product-grid">
      {products.map((product) => (
        <article className="product-card" key={product.id}>
          <div className="product-image">
            {product.image_url ? (
              <img src={product.image_url} alt={product.name} />
            ) : (
              <span>✿</span>
            )}
            {product.is_featured && <span className="product-badge">Bestseller</span>}
          </div>
          <div className="product-copy">
            <h2>{product.name}</h2>
            {product.description && <p>{product.description}</p>}
            <div className="product-meta">
              {product.burn_time && <span>{product.burn_time}</span>}
              <strong>{money(product.price)}</strong>
              <button
                className="add-button"
                type="button"
                aria-label={`Add ${product.name} to cart`}
                onClick={() => onAdd(product)}
              >
                <Plus size={16} /> Add
              </button>
            </div>
          </div>
        </article>
      ))}
    </div>
  );
}

function CartDrawer({
  items,
  subtotal,
  fragrances,
  onFragrance,
  onClose,
  onQuantity,
  onSubmit,
  checkoutError,
  checkingOut,
  paymentConfig,
  paymentOrder,
  paymentStatus,
  whatsappNumber,
  receiptError,
  submittingReceipt,
  onSubmitReceipt,
}) {
  const [deliveryMethod, setDeliveryMethod] = useState("home_delivery");
  const deliveryFee = deliveryMethod === "home_delivery" ? 90 : 0;
  const total = subtotal + deliveryFee;

  return (
    <div className="drawer-backdrop" role="presentation" onMouseDown={onClose}>
      <aside className="drawer" onMouseDown={(event) => event.stopPropagation()}>
        <header className="drawer-header">
          <div>
            <p>Your basket</p>
            <h2>{paymentOrder ? "Complete payment" : "Cart"}</h2>
          </div>
          <button className="icon-button" type="button" onClick={onClose} aria-label="Close cart">
            <X size={20} />
          </button>
        </header>
        {paymentOrder ? (
          <PaymentPanel
            order={paymentOrder.order}
            accessToken={paymentOrder.payment_access_token}
            paymentConfig={paymentConfig}
            paymentStatus={paymentStatus}
            whatsappNumber={whatsappNumber}
            receiptError={receiptError}
            submittingReceipt={submittingReceipt}
            onSubmitReceipt={onSubmitReceipt}
          />
        ) : items.length ? (
          <>
            <div className="drawer-items">
              {items.map((item) => (
                <article className="cart-row" key={item.id}>
                  <img src={item.image_url} alt="" />
                  <div className="cart-product">
                    <strong>{item.name}</strong>
                    <span>{money(item.price)}</span>
                    {needsFragrance(item) && (
                      <label className="fragrance-field">
                        Fragrance
                        <select
                          required
                          value={fragrances[item.id] || ""}
                          onChange={(event) =>
                            onFragrance(item.id, event.target.value)
                          }
                        >
                          <option value="" disabled>
                            Choose a fragrance
                          </option>
                          {FRAGRANCES.map((fragrance) => (
                            <option key={fragrance} value={fragrance}>
                              {fragrance}
                            </option>
                          ))}
                        </select>
                      </label>
                    )}
                  </div>
                  <div className="stepper">
                    <button type="button" onClick={() => onQuantity(item.id, -1)} aria-label="Decrease quantity">
                      <Minus size={14} />
                    </button>
                    <span>{item.quantity}</span>
                    <button type="button" onClick={() => onQuantity(item.id, 1)} aria-label="Increase quantity">
                      <Plus size={14} />
                    </button>
                  </div>
                </article>
              ))}
            </div>
            <form className="checkout-form" onSubmit={onSubmit}>
              <h3>Delivery & contact details</h3>
              <input name="name" placeholder="Full name" autoComplete="name" required />
              <input
                name="email"
                type="email"
                placeholder="Email address"
                autoComplete="email"
                required
              />
              <input
                name="phone"
                type="tel"
                placeholder="Phone number"
                autoComplete="tel"
                required
              />
              <label className="field-label" htmlFor="delivery-method">
                How would you like to receive your order?
              </label>
              <select
                id="delivery-method"
                name="delivery_method"
                value={deliveryMethod}
                onChange={(event) => setDeliveryMethod(event.target.value)}
              >
                <option value="home_delivery">Home delivery — ₹90</option>
                <option value="madhyamgram_station">
                  Free pickup — Madhyamgram Station
                </option>
                <option value="madhyamgram_chowmatha">
                  Free pickup — Madhyamgram Chowmatha
                </option>
              </select>
              {deliveryMethod === "home_delivery" && (
                <textarea
                  name="delivery_address"
                  placeholder="Complete delivery address"
                  autoComplete="street-address"
                  rows="3"
                  required
                />
              )}
              {deliveryMethod !== "home_delivery" && (
                <input type="hidden" name="delivery_address" value="" />
              )}
              <label className="field-label" htmlFor="order-notes">
                Order notes (optional)
              </label>
              <textarea
                id="order-notes"
                name="notes"
                placeholder="Any other instructions for your order?"
                rows="2"
              />
              {checkoutError && (
                <p className="checkout-error" role="alert">
                  {checkoutError}
                </p>
              )}
              <div className="order-totals">
                <span>Items</span>
                <strong>{money(subtotal)}</strong>
                <span>Delivery</span>
                <strong>{deliveryFee ? money(deliveryFee) : "Free"}</strong>
                <span className="order-grand-total">Total</span>
                <strong className="order-grand-total">{money(total)}</strong>
              </div>
              <p className="payment-help">
                {paymentConfig?.enabled
                  ? "Pay directly to Bees Bloom using any UPI app."
                  : paymentConfig?.error ||
                    (paymentConfig
                      ? "UPI payment is not configured. Please contact Bees Bloom."
                      : "Loading UPI payment settings…")}
              </p>
              <button
                className="checkout-button"
                type="submit"
                disabled={checkingOut || !paymentConfig?.enabled}
              >
                <span>{checkingOut ? "Preparing your order…" : "Pay Now"}</span>
                <strong>{money(total)}</strong>
              </button>
            </form>
          </>
        ) : (
          <div className="empty-cart">
            <ShoppingBag size={38} />
            <h2>Your cart is empty</h2>
            <p>Add a handmade favourite to get started.</p>
            <button type="button" onClick={onClose}>Browse catalogue</button>
          </div>
        )}
      </aside>
    </div>
  );
}

function PaymentPanel({
  order,
  accessToken,
  paymentConfig,
  paymentStatus,
  whatsappNumber,
  receiptError,
  submittingReceipt,
  onSubmitReceipt,
}) {
  const [qrCode, setQrCode] = useState("");
  const [qrError, setQrError] = useState("");
  const [whatsappOpened, setWhatsappOpened] = useState(false);
  const amount = Number(order.total_amount);
  const deliveryMethods = {
    home_delivery: "Home delivery",
    madhyamgram_station: "Madhyamgram Station pickup",
    madhyamgram_chowmatha: "Madhyamgram Chowmatha pickup",
  };
  const orderItems = order.items
    .map((item) => {
      const fragrance = item.custom_preference
        ? ` (${item.custom_preference})`
        : "";
      return `- ${item.quantity} x ${item.product_name}${fragrance} — ${money(
        Number(item.unit_price) * item.quantity,
      )}`;
    })
    .join("\n");
  const whatsappMessage = [
    `Hello Bees Bloom, I have paid for order #${order.id}.`,
    `Name: ${order.customer_name}`,
    `Phone: ${order.customer_phone}`,
    `Email: ${order.customer_email}`,
    `Delivery: ${deliveryMethods[order.delivery_method] || order.delivery_method}`,
    order.delivery_address ? `Address: ${order.delivery_address}` : "",
    order.notes ? `Order notes: ${order.notes}` : "",
    "Items:",
    orderItems,
    `Delivery fee: ${money(order.delivery_fee)}`,
    `Total paid: ${money(amount)}`,
    "I have uploaded my receipt on the website and will attach it here.",
  ]
    .filter(Boolean)
    .join("\n");
  const whatsappUrl = whatsappNumber
    ? `https://wa.me/${whatsappNumber}?text=${encodeURIComponent(whatsappMessage)}`
    : "";
  const upiLink = paymentConfig?.enabled
    ? `upi://pay?${new URLSearchParams({
        pa: paymentConfig.upi_id,
        pn: paymentConfig.payee_name || "Bees Bloom",
        am: amount.toFixed(2),
        cu: "INR",
        tn: `Bees Bloom order ${order.id}`,
        tr: `BB${order.id}`,
      }).toString()}`
    : "";
  const submissionStatus =
    paymentStatus?.submission_status || "awaiting_payment";

  useEffect(() => {
    if (!upiLink) return undefined;
    let active = true;
    QRCode.toDataURL(upiLink, {
      errorCorrectionLevel: "M",
      margin: 2,
      width: 240,
    })
      .then((dataUrl) => {
        if (active) setQrCode(dataUrl);
      })
      .catch((err) => {
        if (active) setQrError(`Could not generate the payment QR code: ${err.message}`);
      });
    return () => {
      active = false;
    };
  }, [upiLink]);

  return (
    <div className="payment-panel">
      <div className="payment-total">
        <span>Order #{order.id} · Amount to pay</span>
        <strong>{money(amount)}</strong>
        <small>Payee: {paymentConfig?.payee_name || "Bees Bloom"}</small>
        <small>UPI ID: {paymentConfig?.upi_id || "Not configured"}</small>
      </div>
      {receiptError && (
        <p className="checkout-error" role="alert">{receiptError}</p>
      )}

      {submissionStatus === "confirmed" ? (
        <div className="payment-status success" role="status">
          <strong>Payment confirmed</strong>
          <span>Bees Bloom has verified your payment. Thank you!</span>
        </div>
      ) : (
        <>
          {paymentStatus?.payment_status === "paid" ? null : (
            <div className="upi-instructions">
              <h3>Pay with any UPI app</h3>
              {qrCode ? (
                <img className="upi-qr" src={qrCode} alt={`UPI payment QR for order ${order.id}`} />
              ) : qrError ? (
                <p className="checkout-error" role="alert">{qrError}</p>
              ) : (
                <div className="qr-placeholder" aria-label="Generating UPI QR code">
                  Generating secure payment QR…
                </div>
              )}
              {upiLink && (
                <a className="upi-open-link" href={upiLink}>
                  Open in a UPI app
                </a>
              )}
              <ol>
                <li>Scan this QR with Google Pay, PhonePe, Paytm, or another UPI app.</li>
                <li>Check the payee and exact amount before you pay.</li>
                <li>Return here and upload a clear photo of your payment receipt.</li>
              </ol>
            </div>
          )}

          {submissionStatus === "submitted" ? (
            <>
              <div className="payment-status pending" role="status">
                <strong>Payment details submitted</strong>
                <span>
                  Your order remains unpaid while Bees Bloom manually verifies your
                  payment. This page will update when it is reviewed.
                </span>
              </div>
              {whatsappUrl && (
                <div className="whatsapp-payment">
                  <strong className="whatsapp-payment-warning">
                    IMPORTANT: Your order will not be confirmed until you send
                    your payment receipt on WhatsApp and Bees Bloom verifies
                    your payment.
                  </strong>
                  <a
                    className="whatsapp-payment-button"
                    href={whatsappUrl}
                    target="_blank"
                    rel="noopener noreferrer"
                    onClick={() => setWhatsappOpened(true)}
                  >
                    <MessageCircle size={19} />
                    Open WhatsApp &amp; send receipt
                  </a>
                  <p className="payment-help">
                    Your order details will be prefilled. Attach the receipt
                    photo, then tap Send in WhatsApp.
                  </p>
                  {whatsappOpened && (
                    <p className="whatsapp-payment-status" role="status">
                      WhatsApp should now be open. This page cannot tell whether
                      you sent the message. Attach the receipt and tap Send there
                      to notify Bees Bloom.
                    </p>
                  )}
                </div>
              )}
            </>
          ) : paymentStatus?.payment_status === "paid" ? (
            <div className="payment-status success" role="status">
              <strong>Payment confirmed</strong>
              <span>Bees Bloom has verified your payment. Thank you!</span>
            </div>
          ) : (
            <>
              {submissionStatus === "rejected" && (
                <div className="payment-status rejected" role="alert">
                  <strong>Payment could not be verified</strong>
                  <span>
                    {paymentStatus.rejection_reason ||
                      "Please contact Bees Bloom or submit corrected payment details."}
                  </span>
                </div>
              )}
              <form className="receipt-form" onSubmit={onSubmitReceipt}>
                <h3>Upload payment receipt</h3>
                <label htmlFor="payment-receipt">Payment screenshot / receipt</label>
                <input
                  id="payment-receipt"
                  name="receipt"
                  type="file"
                  accept="image/jpeg,image/png,image/webp"
                  required
                />
                <p className="receipt-note">
                  Upload a clear, uncropped screenshot showing the amount, date,
                  and payment status. JPEG, PNG, or WebP · Maximum 5 MB.
                </p>
                <button
                  className="checkout-button"
                  type="submit"
                  disabled={submittingReceipt || !accessToken}
                >
                  {submittingReceipt ? "Submitting…" : "Submit Receipt"}
                </button>
                <small className="payment-disclaimer">
                  Uploading a receipt does not confirm payment. Your order stays
                  unpaid until manually checked.
                </small>
              </form>
            </>
          )}
        </>
      )}
    </div>
  );
}

function CustomDrawer({ onClose, onSubmit }) {
  return (
    <div className="drawer-backdrop" role="presentation" onMouseDown={onClose}>
      <aside className="drawer custom-drawer" onMouseDown={(event) => event.stopPropagation()}>
        <header className="drawer-header">
          <div>
            <p>Made for you</p>
            <h2>Custom inquiry</h2>
          </div>
          <button className="icon-button" type="button" onClick={onClose} aria-label="Close inquiry">
            <X size={20} />
          </button>
        </header>
        <form className="checkout-form custom-form" onSubmit={onSubmit}>
          <input name="name" placeholder="Your name" required />
          <input name="phone" placeholder="Phone number" required />
          <input name="occasion" placeholder="Occasion (birthday, wedding…)" />
          <textarea name="message" placeholder="Tell us colours, fragrance, quantity and budget…" rows="5" required />
          <button className="checkout-button" type="submit">
            Send on WhatsApp
          </button>
        </form>
      </aside>
    </div>
  );
}
