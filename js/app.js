"use strict";
const $ = (selector) => document.querySelector(selector);
const dialog = $("dialog");
const escapeHTML = (value) =>
  String(value)
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;");
const money = (n) => new Intl.NumberFormat("ru-RU").format(n) + " ₽";
const icon = (name) => `<svg aria-hidden="true"><use href="#${name}"/></svg>`;
const button = (action, label, style = "", id = "") =>
  `<button type="button" class="${style}" data-act="${action}" data-id="${id}">${label}</button>`;
const picture = (p, style = "") =>
  p.image
    ? `<img class="${style}" src="${escapeHTML(p.image)}" alt="${escapeHTML(p.title)}" referrerpolicy="no-referrer">`
    : icon("bag");
document.addEventListener(
  "error",
  (event) => {
    if (event.target instanceof HTMLImageElement)
      event.target.outerHTML = icon("bag");
  },
  true,
);

let state = { token: $('meta[name="csrf"]').content, products: [], cart: [] };
let category = null,
  pending = false,
  timer,
  returnToCart = false;

function message(text) {
  if (dialog.open) {
    $("#error").textContent = text;
    return;
  }
  clearTimeout(timer);
  $("#notice").textContent = text;
  $("#notice").hidden = false;
  timer = setTimeout(() => ($("#notice").hidden = true), 2800);
}

async function request(action, fields, done) {
  if (pending) return;
  pending = true;
  try {
    const response = await fetch("/api/" + action, {
      method: "POST",
      headers: { "X-CSRF": state.token },
      body: new URLSearchParams(fields),
    });
    const data = await response.json();
    if (!response.ok) return message(data.error || "Проверьте данные.");
    state = data;
    render();
    if (done) done();
  } catch (error) {
    console.error(error);
    message(
      "Не удалось обновить магазин. Проверьте соединение и обновите страницу.",
    );
  } finally {
    pending = false;
  }
}

function buy(p) {
  const item = state.cart.find((x) => x.id === p.id);
  return button(
    item ? "basket" : "buy",
    icon("cart") + (item ? "В корзине · " + item.qty : "В корзину"),
    item ? "dark" : "yellow",
    p.id,
  );
}

function categoryOptions() {
  return [null, ...new Set(state.products.map((x) => x.category))];
}

function categoryLabel(name) {
  if (name === null) return "Все товары";
  return name.toLowerCase() === "все товары" ? "Категория «" + name + "»" : name;
}

function render() {
  $("#username").textContent = state.user?.name || "Войти";
  $("#count").textContent = state.cart.reduce((n, x) => n + x.qty, 0);
  const categories = [null, ...new Set(state.products.map((p) => p.category))];
  if (!categories.includes(category)) category = null;
  $("#categories").innerHTML = categories
    .map((x, i) =>
      button(
        "filter",
        escapeHTML(categoryLabel(x)),
        x === category ? "active" : "",
        i,
      ),
    )
    .join("");
  const q = $("#query").value.toLowerCase().trim();
  const products = state.products.filter(
    (p) =>
      (!category || category === p.category) &&
      [p.title, p.description, p.category].join(" ").toLowerCase().includes(q),
  );
  const order = $("#sort").value;
  products.sort((a, b) =>
    order === "new" ? b.id - a.id : Number(order) * (a.price - b.price),
  );
  $("#amount").textContent = products.length;
  $("#grid").innerHTML =
    products
      .map(
        (p) => `<article>
    ${button("detail", picture(p), "photo", p.id)}
    <div class="info"><small>${escapeHTML(p.category)}</small>
    <h3>${escapeHTML(p.title)}</h3>
    <div class="row"><b class="price">${money(p.price)}</b>${buy(p)}</div></div>
    </article>`,
      )
      .join("") ||
    "<div>Ничего не найдено." + button("reset", "Сбросить фильтры") + "</div>";
}

function modal(title, content) {
  $("#notice").hidden = true;
  $("#modalTitle").textContent = title;
  $("#body").innerHTML = content;
  $("#error").textContent = "";
  if (!dialog.open) dialog.showModal();
  dialog.querySelector("input")?.focus();
}

function auth(signup = false) {
  modal(
    returnToCart ? "Вход для заказа" : "Аккаунт",
    `
    <div class="actions">${button("login", "Вход", signup ? "" : "active")}
    ${button("signup", "Регистрация", signup ? "active" : "")}</div>
    <form data-action="${signup ? "signup" : "login"}">
    ${signup ? '<label>Имя<input name="name" autocomplete="name" maxlength="50" required></label>' : ""}
    <label>Электронная почта<input type="email" name="email" maxlength="254" autocomplete="email" required></label>
    <label>Пароль<input type="password" name="password" minlength="8" maxlength="128"
    placeholder="Минимум 8 символов" autocomplete="${signup ? "new" : "current"}-password" required></label>
    <button class="yellow">${signup ? "Зарегистрироваться" : "Войти"}</button></form>`,
  );
}

function profile() {
  modal(
    "Мой аккаунт",
    `<p>${escapeHTML(state.user.name)}<br>${escapeHTML(state.user.email)}</p>
    ${button("add", "Добавить товар", "yellow")}<b>Мои заказы</b>` +
      (state.orders
        .map(
          (
            o,
          ) => `<details><summary>№ ${o.id} · ${o.created.slice(0, 10)} · ${money(o.total)}</summary>
      ${o.items.map((x) => `<p>${escapeHTML(x.title)} · ${x.qty} × ${money(x.price)}</p>`).join("")}</details>`,
        )
        .join("") || "<p>Заказов пока нет</p>") +
      button("logout", "Выйти", "danger"),
  );
}

function addProduct() {
  modal(
    "Новый товар",
    `<form data-action="add">
    <label>Название<input name="title" maxlength="70" required></label>
    <label>Цена, ₽<input name="price" type="number" min="1" max="9999999" required></label>
    <label>Категория<input name="category" maxlength="30" required></label>
    <label>Описание<input name="description" maxlength="250"></label>
    <label>Фото по ссылке<input name="image" type="url" placeholder="https://" maxlength="1024"></label>
    <button class="yellow">Опубликовать</button></form>`,
  );
}

function basket() {
  const total = state.cart.reduce((n, x) => n + x.price * x.qty, 0);
  modal(
    "Корзина",
    !state.cart.length
      ? "<p>В корзине пока пусто</p>" + button("close", "К покупкам", "yellow")
      : state.cart
          .map(
            (
              p,
            ) => `<div class="line">${picture(p)}<div>${escapeHTML(p.title)}<div class="row">
      ${button("minus", "−", "", p.id)}${p.qty}${button("plus", "+", "", p.id)}
      <b>${money(p.price * p.qty)}</b></div></div>
      <button data-act="delete" data-id="${p.id}" aria-label="Убрать из корзины">×</button></div>`,
          )
          .join("") +
          `<div class="row"><b>Итого</b><b class="price">${money(total)}</b></div>
    <p>Учебный заказ без оплаты и доставки.</p>` +
          button(
            "checkout",
            state.user ? "Оформить заказ" : "Войти для оформления",
            "yellow",
          ),
  );
}

function reset() {
  category = null;
  $("#query").value = "";
  render();
}

$("#query").oninput = render;
$("#sort").onchange = render;
dialog.onclick = (e) => {
  if (e.target === dialog && !pending) {
    const r = dialog.getBoundingClientRect();
    if (
      e.clientX < r.left ||
      e.clientX > r.right ||
      e.clientY < r.top ||
      e.clientY > r.bottom
    )
      dialog.close();
  }
};
document.addEventListener("submit", (e) => {
  e.preventDefault();
  const form = e.target;
  request(form.dataset.action, new FormData(form), () => {
    if (form.dataset.action === "add") {
      dialog.close();
      $("#sort").value = "new";
      reset();
      message("Товар добавлен");
    } else if (state.limited?.length) {
      basket();
      message("При объединении корзин превышен лимит. Оставлено по 99 шт. для товаров: " +
        state.limited.join(", ") + ".");
    } else if (returnToCart) basket();
    else {
      dialog.close();
      message("Вы вошли в аккаунт");
    }
  });
});
document.addEventListener("click", (e) => {
  const target = e.target.closest("[data-act]");
  if (!target || pending) return;
  const action = target.dataset.act,
    id = Number(target.dataset.id);
  const p = state.products.find((x) => x.id === id);
  switch (action) {
    case "close":
      dialog.close();
      break;
    case "reset":
      reset();
      break;
    case "filter":
      category = categoryOptions()[id];
      render();
      break;
    case "account":
      returnToCart = false;
      state.user ? profile() : auth();
      break;
    case "login":
      auth();
      break;
    case "signup":
      auth(true);
      break;
    case "logout":
      request("logout", {}, () => dialog.close());
      break;
    case "add":
      addProduct();
      break;
    case "detail":
      if (p)
        modal(
          p.title,
          picture(p, "big") +
            `<p>${escapeHTML(p.description)}</p>
        <div class="row"><b class="price">${money(p.price)}</b>${buy(p)}</div>` +
            (state.user?.id === p.owner
              ? button("remove", "Удалить из каталога", "danger", id)
              : ""),
        );
      break;
    case "remove":
      if (confirm("Удалить товар из каталога и всех корзин?"))
        request("remove", { id }, () => dialog.close());
      break;
    case "basket":
      basket();
      break;
    case "buy":
      request("cart", { id, delta: 1 }, () => {
        dialog.close();
        message("Товар добавлен в корзину");
      });
      break;
    case "minus":
    case "plus":
    case "delete":
      request(
        "cart",
        { id, delta: { minus: -1, plus: 1, delete: 0 }[action] },
        basket,
      );
      break;
    case "checkout":
      if (!state.user) {
        returnToCart = true;
        auth();
        break;
      }
      request(
        "checkout",
        { summary: state.cart.map((x) => x.id + "x" + x.qty).join(",") },
        () => {
          modal(
            "Заказ № " + state.orders[0].id + " оформлен",
            "<p>Состав заказа сохранён в вашем аккаунте.</p>" +
              button("account", "Мои заказы", "yellow") +
              button("close", "Продолжить покупки"),
          );
        },
      );
      break;
  }
});
request("state");
