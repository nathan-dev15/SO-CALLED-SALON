import {render, screen, waitFor} from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import {useState} from 'react';
import {beforeAll, describe, expect, it} from 'vitest';
import {Drawer} from './drawer';

// jsdom 29 knows the <dialog> element but implements none of its behaviour, so the test stands in for the
// browser: showModal opens it, close() fires `close`, and Escape fires `cancel` then closes, as the HTML
// standard says. Nothing here runs in the app; the app uses the browser's own dialog.
beforeAll(() => {
  const dialog = window.HTMLDialogElement.prototype as unknown as {showModal: () => void; close: () => void};
  dialog.showModal = function showModal(this: HTMLDialogElement) {
    this.setAttribute('open', '');
    this.querySelector<HTMLElement>('button, [href], input, select, textarea')?.focus();
  };
  dialog.close = function close(this: HTMLDialogElement) {
    if (!this.hasAttribute('open')) return;
    this.removeAttribute('open');
    this.dispatchEvent(new window.Event('close'));
  };
  window.addEventListener('keydown', (event) => {
    if (event.key !== 'Escape') return;
    const open = document.querySelector<HTMLDialogElement>('dialog[open]');
    if (open && open.dispatchEvent(new window.Event('cancel', {cancelable: true}))) open.close();
  });
});

/** The app's shape: a trigger that opens the sheet and gets focus back when it closes. */
function Page({title = 'Appointment'}: {title?: string}) {
  const [open, setOpen] = useState(false);
  return <>
    <button type="button" onClick={() => setOpen(true)}>Details</button>
    <Drawer open={open} title={title} onClose={() => setOpen(false)}><button type="button">Reschedule</button></Drawer>
  </>;
}

const openSheet = async () => userEvent.click(screen.getByRole('button', {name: 'Details'}));

describe('Drawer', () => {
  it('opens as a modal sheet named by its title', async () => {
    render(<Page />);
    await openSheet();
    expect(screen.getByRole('dialog', {name: 'Appointment'})).toBeVisible();
    expect(screen.getByRole('button', {name: 'Reschedule'})).toBeInTheDocument();
  });

  it('closes on Escape and gives focus back to the trigger', async () => {
    render(<Page />);
    await openSheet();
    await userEvent.keyboard('{Escape}');
    expect(screen.queryByRole('dialog')).toBeNull(); // a closed dialog is out of the accessibility tree
    await waitFor(() => expect(screen.getByRole('button', {name: 'Details'})).toHaveFocus());
  });

  it('closes from its own close button, which names what it closes', async () => {
    render(<Page />);
    await openSheet();
    await userEvent.click(screen.getByRole('button', {name: 'Close Appointment'}));
    expect(screen.queryByRole('dialog')).toBeNull();
    await waitFor(() => expect(screen.getByRole('button', {name: 'Details'})).toHaveFocus());
  });

  it('tells the page it closed, so the parent state follows', async () => {
    render(<Page />);
    await openSheet();
    await userEvent.keyboard('{Escape}');
    await openSheet(); // only possible if `open` went back to false
    expect(screen.getByRole('dialog', {name: 'Appointment'})).toBeVisible();
  });

  it('puts focus inside the sheet rather than leaving it behind on the page', async () => {
    render(<Page />);
    await openSheet();
    await waitFor(() => expect(screen.getByRole('button', {name: 'Close Appointment'})).toHaveFocus());
  });

  it('writes no inline style: the sheet is positioned by tokens.css', async () => {
    const {container} = render(<Page />);
    await openSheet();
    expect(container.querySelector('[style]')).toBeNull();
    expect(container.querySelector('dialog')).toHaveClass('ui-drawer');
  });
});
