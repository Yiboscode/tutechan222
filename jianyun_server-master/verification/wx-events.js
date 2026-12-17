// Inserted only in the transient tourist project. The old IDE cannot serialize native input objects
// through App.callFunction. Cross that boundary using a string and construct only the event here.
getApp().testWorkEvent = (raw) => {
  try {
    const { name, type, point } = JSON.parse(raw)
    const b = /* compiled keys */ null
    const review = ['openLeave', 'opinion', 'approve'].includes(name)
    if (!review && !['sign', 'signer', 'enable', 'start', 'move', 'end', 'confirm'].includes(name))
      return 'unexpected event'
    const stack = getCurrentPages(),
      page = stack[stack.length - 1]
    if (page.route !== 'pages/liyun-work/' + (review ? 'approval' : 'delivery')) return 'wrong route'
    const owner =
      review || ['sign', 'signer', 'confirm'].includes(name)
        ? page
        : page.selectComponent('.r') || page.selectComponent('signature-pad')
    if (!owner) return 'missing pad ' + page.selectAllComponents('.r').length
    const model =
      name === 'openLeave'
        ? owner.data[b.applications].find((item) => item[b.title] === '家庭事务')
        : name === 'sign'
        ? owner.data[b.rows][0]
        : owner.data
    const key = model[b[name]]
    if (typeof owner[key] !== 'function') return 'missing binding ' + name + ' ' + String(key).slice(0, 16)
    const touches = point ? [{ identifier: 1, x: point[0], y: point[1], pageX: point[0], pageY: point[1] }] : []
    const target = { id: point ? 'receiptPad' : '', dataset: {} }
    const detail =
      name === 'opinion'
        ? { value: '本机微信复核', cursor: 6 }
        : name === 'signer'
        ? { value: '本机微信签收', cursor: 6 }
        : {}
    owner[key]({
      type,
      target,
      currentTarget: target,
      detail,
      timeStamp: Date.now(),
      touches,
      changedTouches: touches,
    })
    return 'ok'
  } catch (error) {
    return String(error.message).slice(0, 120)
  }
}
