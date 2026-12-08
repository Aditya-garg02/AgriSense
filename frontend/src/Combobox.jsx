import { useEffect, useId, useRef, useState } from 'react'
import { ChevronDown } from 'lucide-react'

export function Combobox({ label, optional, options, value, onChange, placeholder, disabled, noOptions, leading: Icon }) {
  const id = useId()
  const input = useRef(null)
  const selected = options.find((option) => option.value === value)
  const [query, setQuery] = useState(selected?.label ?? '')
  const [open, setOpen] = useState(false)
  const [filter, setFilter] = useState(false)
  const [active, setActive] = useState(-1)
  const shown = options.filter((option) =>
    !filter || `${option.label} ${option.search ?? ''}`.toLocaleLowerCase().includes(query.trim().toLocaleLowerCase()),
  )

  useEffect(() => {
    if (!open) setQuery(selected?.label ?? '')
  }, [selected?.label, open])

  function close() {
    setOpen(false)
    setFilter(false)
    setActive(-1)
  }

  function choose(option) {
    onChange(option.value)
    setQuery(option.label)
    close()
  }

  function keys(event) {
    if (event.key === 'Escape' && open) {
      event.preventDefault()
      close()
    } else if (event.key === 'ArrowDown' || event.key === 'ArrowUp') {
      event.preventDefault()
      setOpen(true)
      const next = event.key === 'ArrowDown' ? active + 1 : active <= 0 ? shown.length - 1 : active - 1
      const index = Math.max(0, Math.min(shown.length - 1, next))
      setActive(index)
      requestAnimationFrame(() => document.getElementById(`${id}-option-${index}`)?.scrollIntoView({ block: 'nearest' }))
    } else if (event.key === 'Enter' && open && (shown[active] || (filter && shown.length === 1 && shown[0]))) {
      event.preventDefault()
      choose(shown[active] ?? shown[0])
    }
  }

  return (
    <div className="control-group combo">
      <label htmlFor={id}>{label} {optional && <span className="optional">{optional}</span>}</label>
      <div className={`control combo-control${Icon ? ' has-icon' : ''}`}>
        {Icon && <Icon aria-hidden="true" className="input-icon" size={17} />}
        <input
          id={id} ref={input} role="combobox" aria-autocomplete="list" aria-expanded={open && !disabled}
          aria-required={!optional} aria-controls={open && !disabled ? `${id}-list` : undefined}
          aria-activedescendant={open && shown[active] ? `${id}-option-${active}` : undefined}
          disabled={disabled} autoComplete="off" value={query} placeholder={placeholder}
          onFocus={() => { setOpen(true); input.current?.select() }}
          onBlur={close} onKeyDown={keys}
          onChange={(event) => { setQuery(event.target.value); setActive(-1); setFilter(true); setOpen(true) }}
        />
        <span aria-hidden="true" className="input-chevron"><ChevronDown size={16} /></span>
      </div>
      {open && !disabled && (
        <ul className="combo-list" id={`${id}-list`} role="listbox" aria-label={label}>
          {shown.map((option, index) => (
            <li key={option.value} id={`${id}-option-${index}`} role="option"
              aria-selected={option.value === value} className={index === active ? 'active' : ''}
              onPointerDown={(event) => event.preventDefault()} onPointerMove={() => setActive(index)}
              onClick={() => choose(option)}>{option.label}</li>
          ))}
          {!shown.length && <li className="no-options" role="presentation">{noOptions}</li>}
        </ul>
      )}
    </div>
  )
}
