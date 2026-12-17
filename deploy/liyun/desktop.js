// Only loaded for a wide top-level browser in the IP preview package.
// Nested browsing keeps UniApp's rpx layout, popups and bottom tabs at phone size.
const root = document.querySelector('#preview-desktop').content.cloneNode(true)
document.body.replaceChildren(root)
document.title = '澧沄臻品 · 商城与岗位工作台'
const one = (selector) => document.querySelector('.ly-desk ' + selector)
const all = (selector) => [...document.querySelectorAll('.ly-desk ' + selector)]
const mobile = one('iframe')
const pages = all('nav button')
function selectPage(button) {
  for (const page of pages) page.setAttribute('aria-pressed', String(button === page))
  mobile.src = button.dataset.page
}
pages.forEach(button => button.onclick = () => selectPage(button))
selectPage(pages.find(button => button.dataset.page === location.pathname) || pages[0])

const list = one('.results')
const count = one('.result-count')
const input = one('input')
const [previous, next] = all('.turn button')
const modal = one('dialog')
const size = 4
let page = 1
let term = ''
let controller
const price = n => '¥' + (n / 100).toFixed(2)
function el(tag, text) {
  const n = document.createElement(tag)
  n.textContent = text
  return n
}
function photo(item) {
  const url = item.images?.[0]?.url
  return typeof url === 'string' && /^\/mall-api\/media\/m_[a-zA-Z0-9_-]+$/.test(url) ? url : '/static/liyun/peaks.jpg'
}
function product(item) {
  const button = el('button', '')
  const picture = document.createElement('img')
  picture.alt = ''
  picture.src = photo(item)
  const body = el('span', '')
  body.append(el('b', item.name), el('small', item.merchant_name + ' · 库存 ' + item.stock))
  button.append(picture, body, el('strong', price(item.price_cents)))
  button.onclick = () => {
    one('dialog img').src = photo(item)
    one('dialog small').textContent = item.merchant_name + ' · ' + item.category
    one('dialog h2').textContent = item.name
    one('dialog p').textContent = item.description + ' · 库存 ' + item.stock
    one('dialog strong').textContent = price(item.price_cents)
    modal.showModal()
  }
  return button
}
one('dialog button').onclick = () => modal.close()
modal.onclick = e => {
  const r = modal.getBoundingClientRect()
  if (e.target === modal && (e.clientX < r.left || e.clientX > r.right || e.clientY < r.top || e.clientY > r.bottom)) modal.close()
}

async function load(q, target) {
  controller?.abort()
  const active = new AbortController()
  controller = active
  const timeout = setTimeout(() => active.abort(), 12000)
  previous.disabled = next.disabled = true
  count.textContent = '查询中…'
  list.setAttribute('aria-busy', 'true')
  all('.queries button').forEach(button => button.setAttribute('aria-pressed', String(button.dataset.term === q)))
  try {
    const params = new URLSearchParams({ q, page: String(target), page_size: String(size) })
    const response = await fetch('/mall-api/catalog/products?' + params, {
      signal: active.signal, credentials: 'omit', cache: 'no-store'
    })
    if (!response.ok) throw Error()
    const { data } = await response.json()
    if (controller !== active) return
    if (!Array.isArray(data?.items) || !Number.isInteger(data.total)) throw Error()
    const limit = Math.max(1, Math.ceil(data.total / size))
    term = q
    page = target
    count.textContent = '共 ' + data.total + ' 件'
    list.replaceChildren(...data.items.map(product))
    if (!data.items.length) list.append(el('p', '没有匹配的商品，试试其他关键词'))
    one('.turn span').textContent = page + ' / ' + limit
    previous.disabled = page <= 1
    next.disabled = page >= limit
  } catch {
    if (controller !== active) return
    list.replaceChildren(el('p', '商品暂时无法加载，请重新搜索'))
    count.textContent = '查询未完成'
    one('.turn span').textContent = '—'
  } finally {
    clearTimeout(timeout)
    if (controller === active) list.removeAttribute('aria-busy')
  }
}
one('form').onsubmit = e => { e.preventDefault(); load(input.value.trim(), 1) }
all('[data-term]').forEach(b => b.onclick = () => {
  input.value = b.dataset.term
  load(input.value, 1)
})
previous.onclick = () => load(term, page - 1)
next.onclick = () => load(term, page + 1)
load('', 1)
