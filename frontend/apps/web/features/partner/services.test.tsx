import {render, screen, waitFor, within} from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import {beforeAll, beforeEach, describe, expect, it, vi} from 'vitest';
import {stubBackend} from '../../../../test/stub-backend';
import {PartnerPage} from './page';

const jar = vi.hoisted(() => ({get: vi.fn()}));
const router = vi.hoisted(() => ({push: vi.fn(), replace: vi.fn()}));
vi.mock('next/headers', () => ({cookies: async () => jar}));
vi.mock('next/cache', () => ({revalidatePath: vi.fn()}));
vi.mock('next/navigation', () => ({redirect: vi.fn(), notFound: () => {throw new Error('NOT_FOUND');}, unstable_rethrow: vi.fn(), useRouter: () => router, usePathname: () => '/partner/services'}));
const actions = vi.hoisted(() => ({addService: vi.fn(), saveService: vi.fn(), setServiceActive: vi.fn()}));
vi.mock('./services/actions', () => actions);

beforeAll(() => {
  const d = window.HTMLDialogElement.prototype as unknown as {showModal: () => void; close: () => void};
  d.showModal = function (this: HTMLDialogElement) {this.setAttribute('open', '');};
  d.close = function (this: HTMLDialogElement) {if (!this.hasAttribute('open')) return; this.removeAttribute('open'); this.dispatchEvent(new window.Event('close'));};
});
beforeEach(() => {
  jar.get.mockReturnValue({value: 'test-token'});
  for (const action of Object.values(actions)) action.mockResolvedValue({ok: true, message: 'Done.'});
});

const KUMAR = '11111111-1111-4111-8111-111111111111';
const ARUN = '22222222-2222-4222-8222-222222222222';
const choices = {categories: ['Beard & grooming', 'Haircut'], stylists: [{id: ARUN, name: 'Arun'}, {id: KUMAR, name: 'Kumar'}]};
const cut = {id: '33333333-3333-4333-8333-333333333333', values: {name: 'Classic haircut', price: 200, duration_minutes: 25, category: 'Haircut', customer_group: 'men', active: true, stylists: 'Kumar', stylist_ids: KUMAR}};

async function open(rows: typeof cut[] = [cut], {write = true, reply = choices as unknown, query = {}, total = rows.length} = {}) {
  const permissions = ['tenant_admin.services.read', ...(write ? ['tenant_admin.services.write'] : [])];
  const fetchMock = stubBackend({
    SESSION_ENDPOINT: {body: {role: 'TENANT_ADMIN', permissions}},
    TENANT_ADMIN_SERVICES_PATH: {body: {rows, total, all_total: total, options: {status: [], category: [], customer_group: []}}},
    'TENANT_ADMIN_SERVICES_PATH/choices': reply ? {body: reply} : {body: {}, status: 500},
    TENANT_ADMIN_SUBSCRIPTIONS_PATH: {body: {rows: [{id: 's', values: {subscription_status: 'active'}}]}},
  });
  const {container} = render(await PartnerPage({slug: 'services', query}));
  return {fetchMock, container};
}
const panel = (name: string) => within(screen.getByRole('dialog', {name}));
async function openAdd() {
  await userEvent.click(screen.getByRole('button', {name: /Add service/}));
  return panel('Add service');
}
async function openEdit() {
  await userEvent.click(screen.getByRole('button', {name: 'Edit Classic haircut'}));
  return panel('Edit Classic haircut');
}

describe('owner services list', () => {
  it('shows every column of a service', async () => {
    await open();
    for (const name of ['Classic haircut', 'Haircut', '₹200', '25 min', 'Men', 'Kumar', 'Active']) expect(screen.getByRole('cell', {name})).toBeInTheDocument();
  });

  it('says so when nobody does a service, and when it is inactive', async () => {
    await open([{...cut, values: {...cut.values, stylists: '', stylist_ids: '', active: false}}]);
    expect(screen.getByRole('cell', {name: 'No stylist, not bookable'})).toBeInTheDocument();
    expect(screen.getByRole('cell', {name: 'Inactive'})).toBeInTheDocument();
  });

  it('asks the backend for what the address says, and drops what it does not know', async () => {
    const {fetchMock} = await open([cut], {query: {search: 'cut', status: 'inactive', customer_group: 'pets', category: 'Haircut', sort: 'price', dir: 'desc', page: '2', per: '20'}, total: 21});
    const asked = fetchMock.mock.calls.map(([url]) => new URL(String(url))).find((url) => url.pathname === '/TENANT_ADMIN_SERVICES_PATH')!;
    expect(Object.fromEntries(asked.searchParams)).toEqual({search: 'cut', status: 'inactive', category: 'Haircut', sort: 'price', desc: 'true', limit: '20', cursor: Buffer.from('20').toString('base64url')});
  });

  it('sorts by a column through the address', async () => {
    await open();
    await userEvent.click(screen.getByRole('button', {name: 'Price'}));
    expect(router.replace).toHaveBeenCalledWith('/partner/services?sort=price', {scroll: false});
  });

  it('offers no change without the write permission, and does not ask for the choices', async () => {
    const {fetchMock} = await open([cut], {write: false});
    expect(screen.queryByRole('button', {name: /Add service|Edit/})).not.toBeInTheDocument();
    expect(fetchMock.mock.calls.some(([url]) => String(url).endsWith('/choices'))).toBe(false);
  });

  it('says the page is unavailable when the choices cannot be loaded', async () => {
    await open([cut], {reply: null});
    expect(screen.getByRole('alert')).toBeInTheDocument();
    expect(screen.queryByRole('button', {name: /Add service/})).not.toBeInTheDocument();
  });
});

describe('adding a service', () => {
  it('sends the typed values, with every stylist chosen to begin with, and closes', async () => {
    await open([]);
    const form = await openAdd();
    await userEvent.type(form.getByLabelText('Service name'), ' Beard trim ');
    await userEvent.selectOptions(form.getByLabelText('Category'), 'Beard & grooming');
    await userEvent.type(form.getByLabelText('Price (₹)'), '99.50');
    await userEvent.type(form.getByLabelText('Duration (minutes)'), '15');
    await userEvent.click(form.getByRole('button', {name: 'Add service'}));
    expect(actions.addService).toHaveBeenCalledExactlyOnceWith({name: 'Beard trim', category: 'Beard & grooming', price: 99.5, duration_minutes: 15, customer_group: 'everyone', stylist_ids: [ARUN, KUMAR]});
    await waitFor(() => expect(screen.queryByRole('dialog', {name: 'Add service'})).not.toBeInTheDocument());
  });

  it('marks every wrong field, focuses the first and sends nothing', async () => {
    await open([]);
    const form = await openAdd();
    await userEvent.type(form.getByLabelText('Price (₹)'), '1.005');
    await userEvent.type(form.getByLabelText('Duration (minutes)'), '0');
    await userEvent.click(form.getByRole('button', {name: 'Add service'}));
    for (const text of ['Enter the service name.', 'Choose a category.', 'Enter a price such as 200 or 199.50.', 'Enter whole minutes from 1 to 1440.']) expect(form.getByText(text)).toBeInTheDocument();
    expect(form.getByLabelText('Service name')).toHaveFocus();
    expect(actions.addService).not.toHaveBeenCalled();
  });
});

describe('editing a service', () => {
  it('sends only what changed, once, however often Save is pressed', async () => {
    let finish = (_: unknown) => {};
    actions.saveService.mockReturnValue(new Promise((resolve) => {finish = resolve;}));
    await open();
    const form = await openEdit();
    await userEvent.clear(form.getByLabelText('Price (₹)'));
    await userEvent.type(form.getByLabelText('Price (₹)'), '250');
    await userEvent.click(form.getByRole('checkbox', {name: 'Arun'}));
    const button = form.getByRole('button', {name: 'Save changes'});
    button.click();
    button.click();
    await waitFor(() => expect(form.getByRole('button', {name: 'Saving…'})).toBeDisabled());
    expect(actions.saveService).toHaveBeenCalledExactlyOnceWith(cut.id, {price: 250, stylist_ids: [ARUN, KUMAR]});
    finish({ok: true, message: 'Service saved.'});
    await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument());
  });

  it('sends nothing when nothing changed', async () => {
    await open();
    const form = await openEdit();
    await userEvent.click(form.getByRole('button', {name: 'Save changes'}));
    expect(form.getByText('There are no changes to save.')).toBeInTheDocument();
    expect(actions.saveService).not.toHaveBeenCalled();
  });

  it('keeps what was typed and marks the name when it is taken', async () => {
    actions.saveService.mockResolvedValue({ok: false, message: 'Check the marked fields.', errors: {name: 'You already have a service with this name.'}});
    await open();
    const form = await openEdit();
    await userEvent.clear(form.getByLabelText('Service name'));
    await userEvent.type(form.getByLabelText('Service name'), 'Beard trim');
    await userEvent.click(form.getByRole('button', {name: 'Save changes'}));
    expect(await form.findByText('You already have a service with this name.')).toBeInTheDocument();
    expect(form.getByLabelText('Service name')).toHaveValue('Beard trim');
  });

  it('keeps a category that is no longer offered', async () => {
    await open([{...cut, values: {...cut.values, category: 'Threading'}}]);
    const form = await openEdit();
    expect(form.getByLabelText('Category')).toHaveValue('Threading');
  });

  it('warns when nobody is chosen', async () => {
    await open();
    const form = await openEdit();
    await userEvent.click(form.getByRole('checkbox', {name: 'Kumar'}));
    expect(form.getByText('Nobody is chosen, so customers cannot book this service.')).toBeInTheDocument();
  });

  it('asks before deactivating, and activates at once', async () => {
    await open();
    let form = await openEdit();
    await userEvent.click(form.getByRole('button', {name: 'Deactivate service'}));
    expect(actions.setServiceActive).not.toHaveBeenCalled();
    await userEvent.click(form.getByRole('button', {name: 'Yes, deactivate'}));
    expect(actions.setServiceActive).toHaveBeenCalledExactlyOnceWith(cut.id, false);
    document.body.innerHTML = '';
    await open([{...cut, values: {...cut.values, active: false}}]);
    form = await openEdit();
    await userEvent.click(form.getByRole('button', {name: 'Activate service'}));
    expect(actions.setServiceActive).toHaveBeenLastCalledWith(cut.id, true);
  });
});
