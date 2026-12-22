'use strict';

const $ = (selector) => document.querySelector(selector);
const content = $('#content');
const period = $('#period');
const modal = $('#modal');
const modalBody = $('#modal-body');
const currency = new Intl.NumberFormat('ru-RU', { style: 'currency', currency: 'RUB', minimumFractionDigits: 0 });
const percent = new Intl.NumberFormat('ru-RU', { style: 'percent', maximumFractionDigits: 1 });
const number = new Intl.NumberFormat('ru-RU');
const dateFormatter = new Intl.DateTimeFormat('ru-RU', { dateStyle: 'medium', timeZone: 'UTC' });
const rangeFormatter = new Intl.DateTimeFormat('ru-RU', { dateStyle: 'long', timeZone: 'UTC' });
const money = (cents) => cents == null ? '—' : currency.format(cents / 100);
const percentage = (ratio) => ratio == null ? '—' : percent.format(ratio);
const day = (iso) => dateFormatter.format(new Date(`${iso}T00:00:00Z`));
const pieces = (qty) => `${number.format(qty)} шт.`;
const dateRange = ({ from, to }) => rangeFormatter.formatRange(new Date(`${from}T00:00:00Z`), new Date(`${to}T00:00:00Z`));
const safe = (value) => String(value).replace(/[&<>"']/g, (char) => ({
  '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;',
})[char]);

const sections = { overview: 'Управленческий отчёт', operations: 'Операции', stock: 'Товарные остатки' };
const expenseNames = { commission: 'Комиссия', logistics: 'Логистика', ads: 'Реклама', storage: 'Хранение', other: 'Прочие расходы' };
const metricNames = { revenue: 'Выручка', cogs: 'Себестоимость FIFO', expenses: 'Расходы', profit: 'Прибыль', margin: 'Маржинальность', ...expenseNames };
const fieldNames = { op_date: 'Дата операции', qty: 'Количество', unit_cost: 'Цена закупки', unit_price: 'Цена продажи', ...expenseNames };
const state = { report: null, filter: null, catalog: null, dimension: 'product', drill: null, request: 0 };

async function api(url, options) {
  const response = await fetch(url, options);
  if (!response.ok) {
    const problem = await response.json().catch(() => ({}));
    const field = Array.isArray(problem.detail) && problem.detail[0]?.loc.at(-1);
    throw new Error(typeof problem.detail === 'string' ? problem.detail : field
      ? `Проверьте поле «${fieldNames[field] || field}».`
      : 'Сервер не ответил на запрос. Попробуйте ещё раз.');
  }
  return response.json();
}

function showMessage(selector, text = '') {
  const element = $(selector);
  element.textContent = text;
  element.hidden = !text;
}

async function load(filter = state.filter) {
  const request = ++state.request;
  const query = filter ? `?${new URLSearchParams({ date_from: filter.from, date_to: filter.to })}` : '';
  content.setAttribute('aria-busy', 'true');
  showMessage('#page-error');
  try {
    const report = await api(`/api/dashboard${query}`);
    if (request !== state.request) return false;
    state.filter = filter;
    state.report = report;
    period.elements.from.value = report.period.from;
    period.elements.to.value = report.period.to;
    render();
    return true;
  } catch (error) {
    if (request === state.request) showMessage('#page-error', error.message);
    return false;
  } finally {
    if (request === state.request) content.setAttribute('aria-busy', 'false');
  }
}

function table(headers, rows, label) {
  if (!rows.length) return '<p class="empty">За выбранный период операций нет.</p>';
  return `<div class="table-scroll" tabindex="0" role="region" aria-label="${safe(label)}">
    <table><thead><tr>${headers.map((header) => `<th scope="col">${header}</th>`).join('')}</tr></thead>
      <tbody>${rows.map((row) => `<tr>${row.map((cell, index) => index === 0 ? `<th scope="row">${cell}</th>` : `<td>${cell}</td>`).join('')}</tr>`).join('')}</tbody>
    </table>
  </div>`;
}

function metricButton(label, value, metric, suffix = '') {
  return `<button type="button" class="formula-cell" data-action="drill" data-metric="${metric}">
    <span>${label}</span><strong>${value}${suffix}</strong></button>`;
}

function expenseChart(totals) {
  const kinds = ['commission', 'logistics', 'ads', ...(totals.other ? ['other'] : [])];
  const max = Math.max(...kinds.map((kind) => Math.abs(totals[kind])), 1);
  return kinds.map((kind) => {
    const share = totals.expenses ? percentage(totals[kind] / totals.expenses) : '—';
    return `<button type="button" class="expense-row" data-action="drill" data-metric="${kind}">
      <span>${expenseNames[kind]}</span><strong>${money(totals[kind])}</strong>
      <span class="bar-track" aria-hidden="true"><span class="bar ${totals[kind] < 0 ? 'credit' : ''}" style="--size:${100 * Math.abs(totals[kind]) / max}%"></span></span>
      <span class="expense-tip" aria-hidden="true">Доля расходов: ${share}</span>
    </button>`;
  }).join('');
}

function overview({ totals: t, stock, period: selected }) {
  const groups = state.dimension === 'product' ? state.report.by_product : state.report.by_marketplace;
  return `<div class="summary">
    <section class="profit-panel" aria-labelledby="profit-title">
      <h2 id="profit-title">Прибыль за период</h2>
      <button type="button" class="profit-number" data-action="drill" data-metric="profit" aria-label="Раскрыть прибыль ${money(t.profit)}">${money(t.profit)} <span aria-hidden="true">↗</span></button>
      <div class="profit-margin">Маржинальность <button type="button" data-action="drill" data-metric="margin">${percentage(t.margin)}</button> <span>Валовая ${percentage(t.gross_margin)}</span></div>
      <div class="formula" aria-label="Состав прибыли">
        ${metricButton('Выручка', money(t.revenue), 'revenue')}
        ${metricButton('Себестоимость FIFO', money(t.cogs), 'cogs')}
        ${metricButton('Расходы', money(t.expenses), 'expenses')}
      </div>
    </section>
    <section class="expense-panel" aria-labelledby="expenses-title">
      <div class="panel-heading"><h2 id="expenses-title">Расходы</h2><button class="text-button" type="button" data-action="drill" data-metric="expenses">${money(t.expenses)}</button></div>
      <div class="expense-chart">${expenseChart(t)}</div>
      <a class="stock-link" href="#stock"><span>В товарных остатках<small>на ${day(selected.to)}</small></span><strong>${money(stock.value)} <span aria-hidden="true">↗</span></strong></a>
    </section>
  </div>
  ${t.shortage ? `<p class="error">Нет партий для ${pieces(t.shortage)} в продажах периода. Себестоимость, прибыль и маржинальность этих продаж не определены.</p>` : ''}
  <section class="ledger" aria-labelledby="breakdown-title">
    <div class="ledger-heading"><h2 id="breakdown-title">Показатели по направлениям</h2>
      <div class="switch" role="group" aria-label="Группировка">
        <button type="button" data-action="dimension" data-dimension="product" aria-pressed="${state.dimension === 'product'}">Товары</button>
        <button type="button" data-action="dimension" data-dimension="marketplace" aria-pressed="${state.dimension === 'marketplace'}">Площадки</button>
      </div>
    </div>
    ${table([state.dimension === 'product' ? 'Товар' : 'Маркетплейс', 'Выручка', 'Себестоимость', 'Расходы', 'Прибыль', 'Маржинальность'], groups.map((row) => [
      `<button class="row-link" type="button" data-action="group" data-id="${row.id}">${safe(row.name)} <span aria-hidden="true">↗</span></button>`,
      money(row.revenue), money(row.cogs), money(row.expenses), `<strong>${money(row.profit)}</strong>`, percentage(row.margin),
    ]), 'Показатели по направлениям')}
  </section>`;
}

function salesTable(rows) {
  return table(['Дата', 'Товар и площадка', 'Кол-во', 'Выручка', 'Себестоимость', 'Расходы', 'Прибыль'], rows.map((row) => [
    `<button class="row-link" type="button" data-action="sale" data-id="${row.id}" aria-label="Продажа ${safe(row.product)}, ${safe(row.marketplace)}, ${day(row.op_date)}">${day(row.op_date)} <span aria-hidden="true">↗</span></button>`,
    `<span>${safe(row.product)}</span><small>${safe(row.marketplace)}</small>`, pieces(row.qty), money(row.revenue), money(row.cogs), money(row.expenses), money(row.profit),
  ]), 'Продажи');
}

function operations({ sales, receipts }) {
  return `<section class="ledger"><div class="ledger-heading"><h2>Продажи</h2><button type="button" class="text-button" data-action="create" data-kind="sale">+ Добавить продажу</button></div>${salesTable(sales)}</section>
    <section class="ledger"><div class="ledger-heading"><h2>Поступления</h2><button type="button" class="text-button" data-action="create" data-kind="receipt">+ Добавить поступление</button></div>
    ${table(['Дата', 'Товар', 'Кол-во', 'Цена закупки', 'Стоимость'], receipts.map((row) => [day(row.op_date), safe(row.product), pieces(row.qty), money(row.unit_cost), money(row.value)]), 'Поступления')}</section>`;
}

function stockPage({ stock }) {
  const products = new Map(state.catalog.products.map((product) => [product.id, { name: product.name, qty: 0, value: 0 }]));
  for (const lot of stock.lots) {
    const summary = products.get(lot.product_id);
    summary.qty += lot.qty;
    summary.value += lot.value;
  }
  return `${stock.shortage ? `<p class="error">На эту дату для ${pieces(stock.shortage)} из продаж не найдены партии. Ниже показаны остатки по известным партиям.</p>` : ''}
  <section class="ledger"><div class="ledger-heading"><h2>По товарам</h2><strong>${pieces(stock.qty)} · ${money(stock.value)}</strong></div>
    ${table(['Товар', 'Остаток', 'Стоимость'], [...products.values()].map((row) => [safe(row.name), pieces(row.qty), money(row.value)]), 'Остатки по товарам')}
  </section>
  <section class="ledger"><div class="ledger-heading"><h2>По партиям</h2></div>
    ${stock.lots.length ? table(['Товар', 'Дата партии', 'Остаток', 'Цена закупки', 'Стоимость'], stock.lots.map((row) => [safe(row.product), day(row.op_date), pieces(row.qty), money(row.unit_cost), money(row.value)]), 'Остатки по партиям') : '<p class="empty">На эту дату нет партий с остатком.</p>'}
  </section>`;
}

function render() {
  const view = Object.hasOwn(sections, location.hash.slice(1)) ? location.hash.slice(1) : 'overview';
  $('#page-title').textContent = sections[view];
  document.querySelectorAll('[data-nav]').forEach((link) => {
    if (link.dataset.nav === view) link.setAttribute('aria-current', 'page');
    else link.removeAttribute('aria-current');
  });
  if (!state.report) return;
  $('#page-subtitle').textContent = view === 'stock'
    ? `Срез на ${day(state.report.period.to)}. Остатки рассчитаны по всем операциям до этой даты.`
    : `Ozon и Wildberries · ${dateRange(state.report.period)}`;
  content.innerHTML = { overview, operations, stock: stockPage }[view](state.report);
}

function openModal(title, html) {
  $('#modal-title').textContent = title;
  modalBody.innerHTML = html;
  if (!modal.open) modal.showModal();
  else modal.querySelector('.close').focus();
  modalBody.scrollTop = 0;
}

function openDrill({ title, rows, metric }) {
  state.drill = { title, rows, metric };
  const column = metric || 'profit';
  const totals = rows.length && column !== 'margin' && rows.every((row) => row[column] != null)
    ? money(rows.reduce((sum, row) => sum + row[column], 0)) : '';
  const { profit, revenue, margin } = state.report.totals;
  const details = metric === 'margin'
    ? `<p class="muted">Прибыль ÷ выручка: ${money(profit)} ÷ ${money(revenue)} = ${percentage(margin)}.</p>`
    : '';
  openModal(title, `${totals ? `<p class="drill-total">${totals}</p>` : ''}${details}${table(
    ['Дата', 'Товар и площадка', metricNames[column]], rows.map((row) => [
      `<button type="button" class="row-link" data-action="sale" data-id="${row.id}">${day(row.op_date)} <span aria-hidden="true">↗</span></button>`,
      `${safe(row.product)}<small>${safe(row.marketplace)}</small>`, column === 'margin' ? percentage(row.margin) : money(row[column]),
    ]), 'Операции в расчёте',
  )}`);
}

async function openSale(id) {
  const back = state.drill ? '<button class="text-button" type="button" data-action="back">← К списку продаж</button>' : '';
  openModal('Продажа', `${back}<p class="muted">Загружаем расчёт…</p>`);
  const placeholder = modalBody.lastElementChild;
  try {
    const { sale: s, allocations, expenses } = await api(`/api/sales/${id}`);
    if (!modal.open || !placeholder.isConnected) return;
    openModal(`${s.product} · ${s.marketplace}`, `${back}
      <p class="muted">${day(s.op_date)} · ${pieces(s.qty)} × ${money(s.unit_price)}</p>
      <dl class="sale-totals"><div><dt>Выручка</dt><dd>${money(s.revenue)}</dd></div><div><dt>FIFO</dt><dd>${money(s.cogs)}</dd></div><div><dt>Расходы</dt><dd>${money(s.expenses)}</dd></div><div><dt>Прибыль</dt><dd>${money(s.profit)}</dd></div></dl>
      ${s.shortage ? `<p class="error">Не хватает партий на ${pieces(s.shortage)}. Себестоимость и прибыль не определены.</p>` : ''}
      <h3>Партии FIFO</h3>${table(['Дата поступления', 'Списано', 'Цена закупки', 'Сумма'], allocations.map((row) => [
        row.receipt_id == null ? 'Нет партии' : `${day(row.op_date)}<small>Партия № ${row.receipt_id}</small>`,
        pieces(row.qty), row.receipt_id == null ? '—' : money(row.unit_cost), row.receipt_id == null ? '—' : money(row.cost),
      ]), 'Партии FIFO')}
      <h3>Расходы продажи</h3>${expenses.length ? table(['Статья', 'Сумма'], expenses.map((row) => [expenseNames[row.kind], money(row.amount)]), 'Расходы продажи') : '<p class="muted">Расходов по этой продаже нет.</p>'}`);
  } catch (error) {
    if (modal.open && placeholder.isConnected) openModal('Продажа', `${back}<p class="error" role="alert">${safe(error.message)}</p>`);
  }
}

function options(items) {
  return items.map(({ id, name }) => `<option value="${id}">${safe(name)}</option>`).join('');
}

function openCreate(kind = 'receipt', values = {}) {
  const sale = kind === 'sale';
  const date = values.op_date || state.report?.period.to || new Date().toISOString().slice(0, 10);
  openModal('Добавить операцию', `<div class="switch form-switch" role="group" aria-label="Тип операции">
    <button type="button" data-action="kind" data-kind="receipt" aria-pressed="${!sale}">Поступление</button>
    <button type="button" data-action="kind" data-kind="sale" aria-pressed="${sale}">Продажа</button>
  </div>
  <form id="operation-form" data-kind="${kind}">
    <div class="form-grid">
      <label>Дата операции<input name="op_date" type="date" value="${safe(date)}" required></label>
      <label>Товар<select name="product_id" required>${options(state.catalog.products)}</select></label>
      ${sale ? `<label class="wide">Площадка<select name="marketplace_id" required>${options(state.catalog.marketplaces)}</select></label>` : ''}
      <label>Количество, шт.<input name="qty" type="number" min="1" max="1000000" step="1" value="${safe(values.qty || '1')}" required></label>
      <label>${sale ? 'Цена продажи' : 'Цена закупки'}, ₽ / шт.<input name="${sale ? 'unit_price' : 'unit_cost'}" type="number" min="0" max="1000000" step="0.01" required></label>
    </div>
    ${sale ? `<fieldset><legend>Расходы на всю продажу, ₽</legend><div class="fees-grid">${['commission', 'logistics', 'ads'].map((key) => `<label>${expenseNames[key]}<input name="${key}" type="number" min="0" max="1000000" step="0.01" value="0" required></label>`).join('')}</div></fieldset>` : ''}
    <p id="form-error" class="error" role="alert" hidden></p>
    <div class="form-actions"><button class="button" type="button" data-action="close">Отмена</button><button class="button primary" type="submit">${sale ? 'Сохранить продажу' : 'Сохранить поступление'}</button></div>
  </form>`);
  if (values.product_id) $('#operation-form').elements.product_id.value = values.product_id;
}

async function saveOperation(form) {
  const button = form.querySelector('[type=submit]');
  button.disabled = true;
  showMessage('#form-error');
  const body = Object.fromEntries(new FormData(form));
  const sale = form.dataset.kind === 'sale';
  try {
    await api(`/api/${sale ? 'sales' : 'receipts'}`, {
      method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body),
    });
  } catch (error) {
    if (form.isConnected) showMessage('#form-error', error.message);
    button.disabled = false;
    return;
  }
  if (form.isConnected) modal.close();
  const date = body.op_date;
  const filter = state.filter;
  const expanded = filter && (filter.from > date || filter.to < date);
  const nextFilter = expanded ? { from: date < filter.from ? date : filter.from, to: date > filter.to ? date : filter.to } : filter;
  const updated = await load(nextFilter);
  const message = sale ? 'Продажа сохранена.' : 'Поступление сохранено.';
  showMessage('#notice', `${message}${updated ? (expanded ? ' Период расширен до даты операции.' : ' Показатели пересчитаны.') : ' Обновите отчёт, чтобы увидеть новые показатели.'}`);
}

period.addEventListener('submit', (event) => {
  event.preventDefault();
  const value = Object.fromEntries(new FormData(period));
  if (value.from > value.to) return showMessage('#page-error', 'Дата начала позже даты окончания.');
  showMessage('#notice');
  load(value);
});

modalBody.addEventListener('submit', (event) => {
  if (event.target.id !== 'operation-form') return;
  event.preventDefault();
  saveOperation(event.target);
});
modal.addEventListener('close', () => { state.drill = null; });
window.addEventListener('hashchange', render);

document.addEventListener('click', (event) => {
  const control = event.target.closest('button[data-action]');
  if (!control) return;
  const { action, metric, id, kind, dimension } = control.dataset;
  switch (action) {
    case 'reset': showMessage('#notice'); load(null); break;
    case 'close': modal.close(); break;
    case 'create': if (state.catalog) openCreate(kind); break;
    case 'kind':
      if (control.getAttribute('aria-pressed') === 'false') {
        openCreate(kind, Object.fromEntries(new FormData($('#operation-form'))));
        modal.querySelector(`[data-kind="${kind}"]`).focus();
      }
      break;
    case 'dimension':
      state.dimension = dimension;
      render();
      content.querySelector(`[data-dimension="${dimension}"]`).focus();
      break;
    case 'drill': openDrill({ title: metricNames[metric], rows: state.report.sales, metric }); break;
    case 'group': {
      const groups = state.dimension === 'product' ? state.report.by_product : state.report.by_marketplace;
      const group = groups.find((row) => row.id === Number(id));
      openDrill({ title: group.name, rows: state.report.sales.filter((row) => row[`${state.dimension}_id`] === group.id) });
      break;
    }
    case 'sale': openSale(id); break;
    case 'back': if (state.drill) openDrill(state.drill); break;
  }
});

async function start() {
  const add = $('[data-action="create"]');
  add.disabled = true;
  render();
  try {
    state.catalog = await api('/api/catalog');
    add.disabled = false;
    await load(null);
  } catch (error) {
    content.setAttribute('aria-busy', 'false');
    showMessage('#page-error', error.message);
  }
}

start();
