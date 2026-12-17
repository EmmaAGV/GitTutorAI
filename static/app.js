const byId = (id) => document.getElementById(id)
const authForm = byId('auth-form')
const messageForm = byId('message-form')
const question = byId('question')
let identity = { csrf: '', username: null }
let registering = false
let thread = null

async function api(path, body) {
  const request = body === undefined ? {} : {
    method: 'POST',
    headers: { 'Content-Type': 'application/json', 'X-CSRF-Token': identity.csrf },
    body: JSON.stringify(body),
  }
  const response = await fetch('/api' + path, request)
  const data = await response.json()
  if (!response.ok) throw new Error(data.error || 'No se pudo completar la operación.')
  return data
}

function element(tag, text, className = '') {
  const item = document.createElement(tag)
  item.textContent = text
  item.className = className
  return item
}

function showError(message = '') {
  const box = byId('error')
  box.hidden = !message
  box.textContent = message
}

function setMode(value) {
  registering = value
  byId('auth-title').textContent = value ? 'Crea tu cuenta' : 'Inicia sesión'
  byId('auth-submit').textContent = value ? 'Crear cuenta' : 'Iniciar sesión'
  byId('switch-mode').textContent = value ? 'Ya tengo una cuenta' : 'Crear cuenta'
  byId('register-hint').hidden = !value
  byId('password').autocomplete = value ? 'new-password' : 'current-password'
  byId('password').minLength = value ? 12 : 0
  byId('password').value = ''
  showError()
}

function renderMessages() {
  const container = byId('messages')
  container.replaceChildren()
  if (!thread?.turns?.length) {
    const empty = element('div', '', 'empty')
    empty.append(element('h1', '¿Qué quieres aprender de Git?'),
      element('p', 'Elige un ejemplo o escribe tu consulta.'))
    for (const [label, prompt] of [
      ['Guía · Commits', '¿Cómo corrijo el mensaje del último commit local sin publicarlo?'],
      ['Guía · Ramas', '¿Cómo creo una rama en Git?'],
      ['GitHub · Licencia', 'Consulta GitHub para saber qué licencia tiene pallets/flask.']
    ]) {
      const chip = element('button', label)
      chip.disabled = busy
      chip.onclick = () => { question.value = prompt; question.focus() }
      empty.append(chip)
    }
    container.append(empty)
    return
  }
  for (const turn of thread.turns) {
    const answer = element('article', '', 'answer')
    const body = element('p', '')
    for (const part of turn.answer.split(/(```[\s\S]*?```|`[^`\n]+`|\*\*[^*]+\*\*|\[[^\]\n]+\]\(https:\/\/github\.com\/[\w.-]+\/[\w.-]+\))/g)) {
      if (part.startsWith('```')) body.append(element('code', part.slice(3,-3).replace(/^\w*\n/, '').trim(), 'block'))
      else if (part.startsWith('`')) body.append(element('code', part.slice(1,-1)))
      else if (part.startsWith('**')) body.append(element('strong', part.slice(2,-2)))
      else {
        const link = part.match(/^\[([^\]\n]+)\]\((https:\/\/github\.com\/[\w.-]+\/[\w.-]+)\)$/)
        if (!link) body.append(part)
        else {
          const anchor = element('a', link[1])
          anchor.href = link[2]
          anchor.target = '_blank'
          anchor.rel = 'noopener noreferrer'
          body.append(anchor)
        }
      }
    }
    answer.append(element('strong', 'GitTutorAI'), body)
    if (turn.github) answer.append(element('p', 'Herramienta utilizada: API de GitHub'))
    if (turn.sources.length) {
      const sources = element('details', '')
      sources.append(element('summary', 'Guía · [1] ' + turn.sources[0].seccion + ' · Ver pasajes'))
      for (const source of turn.sources) {
        const section = element('div', '', 'source')
        section.append(element('strong', `[${source.referencia}] ${source.seccion}`),
          element('p', source.pasaje), element('small', source.archivo))
        sources.append(section)
      }
      answer.append(sources)
    }
    container.append(element('p', turn.question, 'question'), answer)
  }
  container.lastElementChild?.previousElementSibling?.scrollIntoView({block:'start'})
}

async function showThreads() {
  const threads = await api('/threads')
  const list = byId('thread-list')
  list.replaceChildren()
  for (const item of threads) {
    const button = element('button', item.title)
    button.disabled = busy
    button.type = 'button'
    button.setAttribute('aria-current', String(item.id === thread?.id))
    button.addEventListener('click', () => action(async () => {
      thread = await api('/threads/' + item.id)
      renderMessages()
      await showThreads()
    }))
    list.append(button)
  }
  if (!threads.length) list.append(element('p', 'Tu historial aparecerá aquí.'))
}

async function showIdentity() {
  const loggedIn = Boolean(identity.username)
  byId('access').hidden = loggedIn
  byId('workspace').hidden = !loggedIn
  document.querySelector('.account').hidden = !loggedIn
  byId('account-name').textContent = identity.username || ''
  thread = null
  question.value = ''
  renderMessages()
  if (loggedIn) await showThreads()
  else byId('thread-list').replaceChildren()
}

let busy = false
async function action(operation) {
  if (busy) return
  busy = true
  document.querySelectorAll('button').forEach(button => { button.disabled = true })
  document.body.setAttribute('aria-busy', 'true')
  showError()
  try {
    await operation()
  } catch (error) {
    showError(error.message)
  } finally {
    busy = false
    document.querySelectorAll('button').forEach(button => { button.disabled = false })
    document.body.removeAttribute('aria-busy')
  }
}

byId('switch-mode').addEventListener('click', () => { if (!busy) setMode(!registering) })
authForm.addEventListener('submit', (event) => {
  event.preventDefault()
  void action(async () => {
    identity = await api(registering ? '/register' : '/login', {
      username: byId('username').value, password: byId('password').value,
    })
    authForm.reset()
    setMode(false)
    await showIdentity()
  })
})
byId('sign-out').addEventListener('click', () => action(async () => {
  identity = await api('/logout', {})
  await showIdentity()
}))
async function newThread() {
  thread = await api('/threads', {})
  renderMessages()
  await showThreads()
}
byId('new-thread').addEventListener('click', () => action(async () => {
  question.value = ''
  await newThread()
  question.focus()
}))
question.addEventListener('keydown', (event) => {
  if (event.key === 'Enter' && !event.shiftKey && !event.isComposing) {
    event.preventDefault()
    if (!event.repeat) messageForm.requestSubmit()
  }
})
messageForm.addEventListener('submit', (event) => {
  event.preventDefault()
  const text = question.value.trim()
  if (!text) return
  void action(async () => {
    byId('pending').hidden = false
    question.disabled = true
    try {
      if (!thread) await newThread()
      thread = await api('/threads/' + thread.id + '/messages', { question: text })
      question.value = ''
      renderMessages()
      await showThreads()
    } finally {
      byId('pending').hidden = true
      question.disabled = false
      question.focus()
    }
  })
})
void action(async () => {
  identity = await api('/me')
  await showIdentity()
})
