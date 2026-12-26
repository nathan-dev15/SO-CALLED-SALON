'use client';
import {useEffect} from 'react';

/**
 * Shows our own message under a wrong field in place of the browser's bubble, for every form on the page.
 *
 * The rules stay the standard attributes (`required`, `type`, `pattern`, `min`…), so the browser still blocks
 * the submit. Two extras: `data-error` words a `pattern` failure, and `data-match="other_name"` asks for the
 * same value as another field of the form. Mounted once, in the root layout.
 */
export function FormValidation() {
  useEffect(() => watchForms(document), []);
  return null;
}

type Control = HTMLInputElement | HTMLSelectElement | HTMLTextAreaElement;

const isControl = (target: EventTarget | null): target is Control =>
  target instanceof HTMLInputElement || target instanceof HTMLSelectElement || target instanceof HTMLTextAreaElement;

/** The words of the field's label, without the control or the choices inside it. */
function labelOf(control: Control): string {
  const label = control.labels?.[0]?.cloneNode(true) as HTMLElement | undefined;
  label?.querySelectorAll('input, select, textarea').forEach((inner) => inner.remove());
  return label?.textContent?.trim() || control.getAttribute('aria-label') || control.name;
}

/** "Shop name" reads as "shop name" inside a sentence; "PIN code" stays as it is. */
const inSentence = (label: string) => (/^[A-Z][a-z]/.test(label) ? label[0]!.toLowerCase() + label.slice(1) : label);

function messageFor(control: Control): string {
  const {validity} = control;
  const name = inSentence(labelOf(control));
  if (validity.customError) return control.validationMessage;
  if (validity.valueMissing) return `${control instanceof HTMLSelectElement ? 'Choose' : 'Enter'} ${name}.`;
  if (validity.typeMismatch && control.getAttribute('type') === 'email') return 'Enter a valid email address, like name@example.com.';
  if (validity.patternMismatch) return control.dataset.error ?? `Check the format of ${name}.`;
  if (validity.tooShort) return `Use at least ${control.getAttribute('minlength')} characters.`;
  if (validity.rangeUnderflow || validity.rangeOverflow) return `Enter a number from ${control.getAttribute('min')} to ${control.getAttribute('max')}.`;
  if (validity.stepMismatch) return 'Enter a whole number.';
  return `Enter a valid ${name}.`;
}

/** The rules the attributes cannot express: spaces are not an answer, and a repeated value must match. */
function applyOwnRules(control: Control) {
  let problem = '';
  const other = control.dataset.match ? control.form?.elements.namedItem(control.dataset.match) : null;
  if (control.required && control.value !== '' && control.value.trim() === '') problem = `Enter ${inSentence(labelOf(control))}.`;
  else if (other instanceof HTMLInputElement && control.value !== '' && control.value !== other.value) problem = 'The two passwords do not match.';
  control.setCustomValidity(problem);
}

const messageId = (control: Control) => control.dataset.errorId;

function clear(control: Control) {
  const id = messageId(control);
  if (!id) return;
  control.ownerDocument.getElementById(id)?.remove();
  const rest = (control.getAttribute('aria-describedby') ?? '').split(' ').filter((part) => part && part !== id);
  if (rest.length) control.setAttribute('aria-describedby', rest.join(' '));
  else control.removeAttribute('aria-describedby');
  control.removeAttribute('aria-invalid');
  control.classList.remove('ui-invalid');
  delete control.dataset.errorId;
}

let count = 0;

function show(control: Control) {
  let id = messageId(control);
  let message = id ? control.ownerDocument.getElementById(id) : null;
  if (!message) {
    clear(control);
    id = `field-error-${++count}`;
    message = control.ownerDocument.createElement('p');
    message.id = id;
    message.className = 'ui-field-error';
    // After the label, so the message does not become part of the field's name.
    (control.closest('label') ?? control).after(message);
    control.dataset.errorId = id;
    control.setAttribute('aria-describedby', [control.getAttribute('aria-describedby'), id].filter(Boolean).join(' '));
    control.setAttribute('aria-invalid', 'true');
    control.classList.add('ui-invalid');
  }
  message.textContent = messageFor(control);
}

export function watchForms(root: Document): () => void {
  let focused = false;
  const invalid = (event: Event) => {
    const control = event.target;
    if (!isControl(control)) return;
    event.preventDefault(); // no browser bubble
    show(control);
    // One submit reports every wrong field in turn: focus goes to the first.
    if (!focused) {
      focused = true;
      control.focus();
      setTimeout(() => (focused = false));
    }
  };
  const edited = (event: Event) => {
    const control = event.target;
    if (!isControl(control) || !control.form) return;
    const related = [...control.form.elements].filter((other): other is Control => isControl(other) && (other === control || other.dataset.match === control.name));
    for (const field of related) {
      applyOwnRules(field);
      if (messageId(field)) (field.validity.valid ? clear : show)(field);
    }
  };
  const reset = (event: Event) => {
    if (event.target instanceof HTMLFormElement) for (const field of event.target.elements) if (isControl(field)) {
      field.setCustomValidity('');
      clear(field);
    }
  };
  const listeners = [['invalid', invalid], ['input', edited], ['change', edited], ['reset', reset]] as const;
  for (const [type, listener] of listeners) root.addEventListener(type, listener, true);
  return () => listeners.forEach(([type, listener]) => root.removeEventListener(type, listener, true));
}
