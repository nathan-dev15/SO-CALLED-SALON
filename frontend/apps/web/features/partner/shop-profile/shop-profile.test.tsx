import {fireEvent, render, screen, waitFor, within} from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import {beforeEach, describe, expect, it, vi} from 'vitest';
import {HAIR_ID, LISTING_ID, LOGO_ID, NEW_ID, SALON_ID, SPA_ID, categoriesBody, salonBody, type salonValues} from '../../../../../test/shop-profile';
import {stubBackend} from '../../../../../test/stub-backend';
import {PartnerPage} from '../page';

const jar = vi.hoisted(() => ({get: vi.fn()}));
const api = vi.hoisted(() => ({save: vi.fn(), presign: vi.fn(), complete: vi.fn()}));
vi.mock('next/headers', () => ({cookies: async () => jar}));
vi.mock('next/cache', () => ({revalidatePath: vi.fn()}));
vi.mock('next/navigation', () => ({redirect: vi.fn(), unstable_rethrow: vi.fn(), notFound: () => {throw new Error('NOT_FOUND');}}));
vi.mock('./actions', () => ({saveShopProfile: api.save}));
vi.mock('../../uploads/actions', () => ({presignUpload: api.presign, completeUpload: api.complete}));
vi.mock('../../account/delete-account-panel', () => ({DeleteAccountPanel: () => <div>Close my account</div>}));

type Options = {write?: boolean; salon?: object; replies?: Parameters<typeof stubBackend>[0]; without?: string; listed?: number};
async function open(values: Partial<typeof salonValues> = {}, {write = true, salon, replies, without, listed = 200}: Options = {}) {
  const all: Parameters<typeof stubBackend>[0] = {
    SESSION_ENDPOINT: {body: {role: 'TENANT_ADMIN', permissions: ['tenant_admin.salon.read', ...(write ? ['tenant_admin.salon.write'] : [])]}},
    TENANT_ADMIN_SALON_PATH: {body: salon ?? salonBody(values)},
    TENANT_ADMIN_SALON_CATEGORIES_PATH: {body: categoriesBody},
    TENANT_ADMIN_SUBSCRIPTIONS_PATH: {body: {rows: [{id: 's', values: {subscription_status: 'active'}}]}},
    API_MARKETPLACE_PATH: {body: []},
    post: {body: {}}, // file storage: the address `presign` gives
    [`API_MARKETPLACE_PATH/${LISTING_ID}`]: {body: {id: LISTING_ID}, status: listed},
    ...replies,
  };
  if (without) delete all[without];
  const calls = stubBackend(all);
  if (without) vi.stubEnv(without, '');
  const view = render(await PartnerPage({slug: 'salon', query: {}}));
  return {calls, ...view};
}
const field = (name: string) => screen.getByLabelText(name) as HTMLInputElement;
const saveButton = () => screen.getByRole('button', {name: /Save changes|Saving/});
const preview = () => screen.getByRole('region', {name: 'Marketplace preview'});
const png = (name = 'logo.png') => new File(['x'], name, {type: 'image/png'});
const sized = (width: number, height: number) => vi.stubGlobal('createImageBitmap', vi.fn(async () => ({width, height, close: vi.fn()})));
/** fireEvent, because userEvent.upload drops files that `accept` excludes, which a real file dialog lets through. */
const choose = (label: string, file: File) => fireEvent.change(screen.getByLabelText(label), {target: {files: [file]}});

beforeEach(() => {
  jar.get.mockReturnValue({value: 'test-token'});
  api.save.mockResolvedValue({ok: true, message: 'Your shop profile is saved.'});
  api.presign.mockResolvedValue({ok: true, data: {upload_id: NEW_ID, url: 'https://s3.test/post', fields: {}, key: 'k'}});
  api.complete.mockResolvedValue({ok: true, data: {id: NEW_ID}});
  URL.createObjectURL = vi.fn(() => 'blob:chosen');
  URL.revokeObjectURL = vi.fn();
});

describe('the Shop profile page', () => {
  it('has its title, lead, close-account panel and the fields in order', async () => {
    await open();
    expect(screen.getByRole('heading', {level: 1, name: 'Shop profile'})).toBeInTheDocument();
    expect(screen.getByText('Control what customers see in the marketplace.')).toBeInTheDocument();
    expect(screen.getByText('Close my account')).toBeInTheDocument();
    const form = screen.getByRole('form', {name: 'Business details'});
    const names = [...form.querySelectorAll<HTMLInputElement>('input, select, textarea')].map((control) => control.labels?.[0]?.textContent);
    expect(names).toEqual(['Upload banner', 'Upload logo', 'Shop name', 'Category', 'Description', 'Address', 'Area', 'City', 'State', 'PIN code', 'Phone', 'Available chairs']);
    const headings = within(form).getAllByRole('heading', {level: 2}).map((h) => h.textContent);
    expect(headings).toEqual(['Photos', 'Basics', 'Location and contact', 'Capacity']);
    expect(field('PIN code')).toHaveValue('600020');
    expect(field('Available chairs')).toHaveValue('4');
  });

  it('shows no chairs stated as an empty box', async () => {
    await open({chairs: 0});
    expect(field('Available chairs')).toHaveValue('');
  });

  it('writes no inline style, which the production CSP forbids', async () => {
    const {container} = await open({logo_upload_id: LOGO_ID});
    expect(container.querySelector('[style]')).toBeNull();
  });

  it('offers the active categories, and keeps a retired one the shop has', async () => {
    await open({category_id: NEW_ID, category: 'Barber'});
    const options = within(screen.getByLabelText('Category')).getAllByRole('option').map((option) => option.textContent);
    expect(options).toEqual(['Barber (no longer offered)', 'Hair salon', 'Spa']);
    expect(field('Category')).toHaveValue(NEW_ID);
  });

  it.each(['the variable is missing', 'the list cannot be loaded'])('shows the category read-only when %s', async (why) => {
    await open({}, why.includes('variable') ? {without: 'TENANT_ADMIN_SALON_CATEGORIES_PATH'} : {replies: {TENANT_ADMIN_SALON_CATEGORIES_PATH: {body: {}, status: 503}}});
    expect(screen.queryByRole('combobox')).not.toBeInTheDocument();
    expect(field('Category')).toHaveValue('Hair salon');
    expect(field('Category')).toHaveAttribute('readonly');
    await userEvent.type(field('City'), 'x');
    await userEvent.click(saveButton());
    expect(api.save).toHaveBeenCalledWith(SALON_ID, {city: 'Chennaix'});
  });

  it('shows the values and no form without write permission', async () => {
    await open({chairs: 0}, {write: false});
    expect(screen.queryByRole('form')).not.toBeInTheDocument();
    expect(screen.queryByRole('button', {name: 'Save changes'})).not.toBeInTheDocument();
    const details = screen.getByRole('region', {name: 'Business details'});
    expect(within(details).getByText('Tamil Nadu')).toBeInTheDocument();
    expect(within(details).getByText('Not stated')).toBeInTheDocument();
    expect(screen.getByText('Close my account')).toBeInTheDocument();
  });

  it('shows the suspended banner', async () => {
    await open({}, {replies: {TENANT_ADMIN_SUBSCRIPTIONS_PATH: {body: {rows: [{id: 's', values: {subscription_status: 'suspended'}}]}}}});
    expect(screen.getByText('This salon is suspended.')).toBeInTheDocument();
  });

  it('says so when the profile cannot be read or breaks the contract', async () => {
    await open({}, {salon: {rows: [{id: SALON_ID, values: {name: 'Asha Salon'}}]}});
    expect(screen.getByRole('alert')).toHaveTextContent('Service unavailable');
  });

  it('checks a field when the owner leaves it', async () => {
    await open({category_id: '', category: ''});
    await userEvent.clear(field('Shop name'));
    await userEvent.tab();
    expect(field('Shop name')).toHaveAccessibleDescription('Enter the shop name.');
    expect(api.save).not.toHaveBeenCalled();
    await userEvent.tab();
    expect(field('Category')).not.toBeInvalid();
  });

  it('counts the description', async () => {
    await open();
    expect(screen.getByText('16 / 500')).toBeInTheDocument();
    expect(field('Description')).toHaveAccessibleDescription(expect.stringContaining('16 / 500'));
    await userEvent.type(field('Description'), '!');
    expect(screen.getByText('17 / 500')).toBeInTheDocument();
  });
});

describe('the marketplace preview', () => {
  it('draws a picture without a banner, and never claims a verified location', async () => {
    const {container} = await open();
    expect(preview().querySelector('svg')).toBeInTheDocument();
    expect(preview()).toHaveTextContent('Asha Salon');
    expect(preview()).toHaveTextContent('Hair salon · Adyar, Chennai');
    expect(container).not.toHaveTextContent(/verified/i);
  });

  it('shows the saved banner and logo from our own origin', async () => {
    await open({banner_upload_id: NEW_ID, logo_upload_id: LOGO_ID});
    expect(within(preview()).getByRole('img', {name: 'Shop banner'})).toHaveAttribute('src', `/partner/salon-image/banner?v=${NEW_ID}`);
    expect(within(preview()).getByRole('img', {name: 'Shop logo'})).toHaveAttribute('src', `/partner/salon-image/logo?v=${LOGO_ID}`);
  });

  it('falls back to the drawing when the banner cannot be loaded', async () => {
    await open({banner_upload_id: NEW_ID});
    fireEvent.error(within(preview()).getByRole('img', {name: 'Shop banner'}));
    expect(preview().querySelector('svg')).toBeInTheDocument();
  });

  it('keeps showing saved data while the form is edited', async () => {
    await open();
    await userEvent.type(field('Shop name'), ' and Spa');
    expect(preview()).not.toHaveTextContent('Asha Salon and Spa');
  });

  it('opens the listing in a new tab when the shop is listed, asking without the session token', async () => {
    const {calls} = await open();
    const link = within(preview()).getByRole('link', {name: /Preview listing/});
    expect(link).toHaveAttribute('href', `/salons/${LISTING_ID}`);
    expect(link).toHaveAttribute('target', '_blank');
    const [, init] = (calls.mock.calls as unknown as [URL, RequestInit][]).find(([url]) => url.pathname.endsWith(LISTING_ID))!;
    expect(new Headers(init.headers).has('authorization')).toBe(false);
  });

  it.each([
    ['the marketplace does not know it', {}, {listed: 404}],
    ['it has no branch', {listing_id: ''}, {}],
  ])('says what is needed when %s', async (_why, values, options) => {
    await open(values, options);
    expect(screen.queryByRole('link', {name: /Preview listing/})).not.toBeInTheDocument();
    expect(preview()).toHaveTextContent('not on the marketplace yet');
    expect(preview()).toHaveTextContent(/approved.*city.*service.*stylist/);
  });

  it('still loads, without guessing, when the check fails', async () => {
    await open({}, {listed: 503});
    expect(preview()).toHaveTextContent('could not check');
    expect(field('Shop name')).toHaveValue('Asha Salon');
  });
});

describe('saving', () => {
  it('sends only what changed and announces the result', async () => {
    await open();
    await userEvent.selectOptions(screen.getByLabelText('Category'), 'Spa');
    await userEvent.clear(field('Available chairs'));
    await userEvent.click(saveButton());
    expect(api.save).toHaveBeenCalledWith(SALON_ID, {category_id: SPA_ID, chairs: 0});
    expect(await screen.findByText('Your shop profile is saved.')).toHaveAttribute('role', 'status');
  });

  it('never sends saved images back, which the server would check against this account again', async () => {
    await open({logo_upload_id: LOGO_ID, banner_upload_id: NEW_ID});
    await userEvent.type(field('Available chairs'), '0');
    await userEvent.click(saveButton());
    expect(api.save).toHaveBeenCalledWith(SALON_ID, {chairs: 40});
  });

  it('leaves the category out while none is chosen, because it cannot be cleared', async () => {
    await open({category_id: '', category: ''});
    expect(field('Category')).toHaveValue('');
    await userEvent.type(field('City'), 'x');
    await userEvent.click(saveButton());
    expect(api.save).toHaveBeenCalledWith(SALON_ID, {city: 'Chennaix'});
  });

  it('does not call the server when nothing changed', async () => {
    await open({category_id: HAIR_ID});
    await userEvent.click(saveButton());
    expect(api.save).not.toHaveBeenCalled();
    expect(screen.getByText('There are no changes to save.')).toBeInTheDocument();
  });

  it('links each problem to its field, focuses the first and saves nothing', async () => {
    await open();
    await userEvent.clear(field('PIN code'));
    await userEvent.type(field('PIN code'), '012345');
    await userEvent.clear(field('Available chairs'));
    await userEvent.type(field('Available chairs'), '201');
    await userEvent.click(saveButton());
    expect(field('PIN code')).toHaveAccessibleDescription('Enter a PIN code of six digits that does not start with 0.');
    expect(field('PIN code')).toBeInvalid();
    expect(field('PIN code')).toHaveFocus();
    expect(field('Available chairs')).toHaveAccessibleDescription(/whole number from 0 to 200/);
    expect(api.save).not.toHaveBeenCalled();
    await userEvent.type(field('PIN code'), '1');
    expect(field('PIN code')).toBeValid();
    expect(field('PIN code')).toHaveFocus();
  });

  it.each([
    ['', 'Enter the phone number.'],
    ['(044) 2345 6789', 'Enter a 10-digit phone number.'],
    ['91 98765 43210', 'Enter a 10-digit phone number.'],
  ])('refuses the phone %j', async (typed, message) => {
    await open();
    await userEvent.clear(field('Phone'));
    if (typed) await userEvent.type(field('Phone'), typed);
    await userEvent.click(saveButton());
    expect(field('Phone')).toHaveAccessibleDescription(message);
    expect(api.save).not.toHaveBeenCalled();
  });

  it('keeps a chosen logo when the stored phone is invalid', async () => {
    sized(200, 200);
    await open({phone: ''});
    choose('Upload logo', png());
    await screen.findByText('Uploaded. Save changes to use it.');
    await userEvent.click(saveButton());
    expect(field('Phone')).toHaveFocus();
    expect(api.save).not.toHaveBeenCalled();
    expect(screen.getByRole('img', {name: 'New logo'})).toBeInTheDocument();
  });

  it('keeps the typed values and marks the field when the server refuses', async () => {
    api.save.mockResolvedValue({ok: false, message: 'Check the marked field.', errors: {category_id: 'This category is no longer available. Choose another one.'}});
    await open();
    await userEvent.type(field('City'), ' South');
    await userEvent.selectOptions(screen.getByLabelText('Category'), 'Spa');
    await userEvent.click(saveButton());
    expect(await screen.findByRole('alert')).toHaveTextContent('Check the marked field.');
    expect(screen.getByLabelText('Category')).toHaveAccessibleDescription(/no longer available/);
    expect(field('City')).toHaveValue('Chennai South');
    expect(field('Category')).toHaveValue(SPA_ID);
  });

  it('keeps the typed values when the save cannot reach the server', async () => {
    api.save.mockRejectedValue(new TypeError('Failed to fetch'));
    await open();
    await userEvent.type(field('City'), ' South');
    await userEvent.click(saveButton());
    expect(await screen.findByRole('alert')).toHaveTextContent('could not be saved');
    expect(field('City')).toHaveValue('Chennai South');
  });
});

describe('a profile that changed elsewhere, such as in another tab', () => {
  const elsewhere = {category_id: SPA_ID, category: 'Spa', area: 'Besant Nagar', description: 'New words.'};

  /** Saves the phone, then shows the page again as the server now has it. */
  async function savePhone(phone: string, rerender: ReturnType<typeof render>['rerender'], now: Partial<typeof salonValues>) {
    await userEvent.clear(field('Phone'));
    await userEvent.type(field('Phone'), phone);
    await userEvent.click(saveButton());
    await screen.findByText('Your shop profile is saved.');
    stubBackend({
      SESSION_ENDPOINT: {body: {role: 'TENANT_ADMIN', permissions: ['tenant_admin.salon.read', 'tenant_admin.salon.write']}},
      TENANT_ADMIN_SALON_PATH: {body: salonBody({...now, phone})},
      TENANT_ADMIN_SALON_CATEGORIES_PATH: {body: categoriesBody},
      TENANT_ADMIN_SUBSCRIPTIONS_PATH: {body: {rows: [{id: 's', values: {subscription_status: 'active'}}]}},
      [`API_MARKETPLACE_PATH/${LISTING_ID}`]: {body: {id: LISTING_ID}},
    });
    rerender(await PartnerPage({slug: 'salon', query: {}}));
  }

  it('is never undone by later saves here, and is shown here after the first one', async () => {
    const {rerender} = await open();

    await savePhone('9111111111', rerender, elsewhere);

    expect(field('Category')).toHaveValue(SPA_ID);
    expect(field('Area')).toHaveValue('Besant Nagar');
    expect(field('Description')).toHaveValue('New words.');
    expect(screen.getByText('No unsaved changes')).toBeInTheDocument();
    await savePhone('9222222222', rerender, elsewhere);
    expect(api.save.mock.calls.map(([, changes]) => changes)).toEqual([{phone: '9111111111'}, {phone: '9222222222'}]);
  });

  it('keeps what was typed and not yet saved, and saves it next time', async () => {
    api.save.mockImplementation(async () => {
      await userEvent.type(field('City'), 'x'); // typed while the save is on its way
      return {ok: true, message: 'Your shop profile is saved.'};
    });
    const {rerender} = await open();

    await savePhone('9111111111', rerender, elsewhere);

    expect(field('City')).toHaveValue('Chennaix');
  });

  it('follows a value the server tidied, so that it can change elsewhere later', async () => {
    const {rerender} = await open();
    await userEvent.clear(field('PIN code'));
    await userEvent.type(field('PIN code'), '600 041');
    await savePhone('9111111111', rerender, {postal_code: '600041'});

    await savePhone('9222222222', rerender, {postal_code: '600090'});

    expect(field('PIN code')).toHaveValue('600090');
    expect(api.save).toHaveBeenLastCalledWith(SALON_ID, {phone: '9222222222'});
  });
});

describe('saving after the sign-in has expired', () => {
  it('keeps what was typed, links to sign-in in a new tab, and saves on the next try', async () => {
    api.save.mockResolvedValueOnce({ok: false, signIn: true, message: 'We could not confirm your sign-in. What you typed is still here.'});
    await open();
    await userEvent.type(field('City'), 'x');
    await userEvent.click(saveButton());

    const alert = await screen.findByRole('alert');
    expect(alert).toHaveTextContent('What you typed is still here.');
    const link = within(alert).getByRole('link', {name: /Sign in again/});
    expect(link).toHaveAttribute('href', '/partner/login');
    expect(link).toHaveAttribute('target', '_blank');
    expect(field('City')).toHaveValue('Chennaix');

    await userEvent.click(saveButton());
    expect(await screen.findByText('Your shop profile is saved.')).toBeInTheDocument();
    expect(api.save).toHaveBeenLastCalledWith(SALON_ID, {city: 'Chennaix'});
    expect(screen.queryByRole('link', {name: /Sign in again/})).not.toBeInTheDocument();
  });
});

describe('the logo and banner pickers', () => {
  it('uploads, previews and sends the new logo', async () => {
    sized(200, 200);
    await open();
    choose('Upload logo', png());
    expect(await screen.findByText('Uploaded. Save changes to use it.')).toHaveAttribute('role', 'status');
    expect(api.presign).toHaveBeenCalledWith({filename: 'logo.png', content_type: 'image/png', size: 1});
    expect(screen.getByRole('img', {name: 'New logo'})).toHaveAttribute('src', 'blob:chosen');
    await userEvent.click(saveButton());
    expect(api.save).toHaveBeenCalledWith(SALON_ID, {logo_upload_id: NEW_ID});
  });

  it.each([
    ['a wrong type', 'Upload logo', new File(['x'], 'a.gif', {type: 'image/gif'}), [900, 900], 'Choose a JPEG or PNG image.'],
    ['a file over 5 MB', 'Upload logo', new File([new Uint8Array(5 * 1024 * 1024 + 1)], 'a.png', {type: 'image/png'}), [900, 900], 'This image is 5.1 MB. The most you can upload is 5 MB.'],
    ['a small logo', 'Upload logo', png(), [199, 400], 'The logo must be at least 200 x 200 pixels. This one is 199 x 400.'],
    ['a small banner', 'Upload banner', png(), [1200, 399], 'The banner must be at least 1200 x 400 pixels. This one is 1200 x 399.'],
  ])('refuses %s before uploading', async (_what, label, file, [width, height], message) => {
    sized(width!, height!);
    await open();
    choose(label, file);
    expect(await screen.findByText(message)).toHaveAttribute('role', 'alert');
    expect(screen.getByLabelText(label)).toHaveAccessibleDescription(expect.stringContaining(message));
    expect(api.presign).not.toHaveBeenCalled();
  });

  it('refuses a file that is not a readable image', async () => {
    vi.stubGlobal('createImageBitmap', vi.fn(async () => {throw new Error('decode');}));
    await open();
    choose('Upload logo', png());
    expect(await screen.findByText('That image could not be read. Try another file.')).toBeInTheDocument();
    expect(api.presign).not.toHaveBeenCalled();
  });

  it('cannot save while an upload is running or a save is pending', async () => {
    sized(1200, 400);
    let finishUpload: (value: unknown) => void = () => {};
    api.complete.mockReturnValue(new Promise((resolve) => (finishUpload = resolve)));
    await open();
    choose('Upload banner', png('banner.png'));
    expect(await screen.findByRole('progressbar', {name: 'Uploading banner'})).toBeInTheDocument();
    expect(saveButton()).toHaveAttribute('aria-disabled', 'true');
    fireEvent.submit(screen.getByRole('form', {name: 'Business details'}));
    expect(api.save).not.toHaveBeenCalled();
    await waitFor(() => expect(api.complete).toHaveBeenCalled());
    finishUpload({ok: true, data: {id: NEW_ID}});
    await waitFor(() => expect(saveButton()).not.toHaveAttribute('aria-disabled'));
    expect(screen.queryByRole('progressbar')).not.toBeInTheDocument();
    let finishSave!: (value: unknown) => void;
    api.save.mockReturnValueOnce(new Promise((resolve) => (finishSave = resolve)));
    await userEvent.click(saveButton());
    fireEvent.submit(screen.getByRole('form', {name: 'Business details'}));
    expect(api.save).toHaveBeenCalledTimes(1);
    finishSave({ok: true, message: 'Your shop profile is saved.'});
  });

  it('keeps the saved image and says so when the upload fails', async () => {
    sized(500, 500);
    api.presign.mockRejectedValue(new TypeError('Failed to fetch'));
    await open({logo_upload_id: LOGO_ID});
    choose('Replace logo', png());
    expect(await screen.findByText('The image could not be uploaded. Try again.')).toBeInTheDocument();
    expect(screen.getByRole('img', {name: 'Current logo'})).toBeInTheDocument();
    expect(saveButton()).toBeEnabled();
  });

  it('sends an empty id when a saved image is removed', async () => {
    await open({logo_upload_id: LOGO_ID});
    await userEvent.click(screen.getByRole('button', {name: 'Remove logo'}));
    expect(screen.queryByRole('img', {name: 'Current logo'})).not.toBeInTheDocument();
    expect(screen.getByText('The logo will be removed when you save changes.')).toBeInTheDocument();
    expect(screen.getByLabelText('Upload logo')).toHaveFocus();
    await userEvent.click(saveButton());
    expect(api.save).toHaveBeenCalledWith(SALON_ID, {logo_upload_id: ''});
  });

  it('sends nothing for an image that was chosen and removed again', async () => {
    sized(300, 300);
    await open();
    choose('Upload logo', png());
    await userEvent.click(await screen.findByRole('button', {name: 'Remove logo'}));
    await userEvent.click(saveButton());
    expect(api.save).not.toHaveBeenCalled();
  });
});

describe('the save bar', () => {
  it('counts unsaved changes', async () => {
    await open();
    expect(screen.getByText('No unsaved changes')).toBeInTheDocument();
    await userEvent.type(field('City'), 'x');
    expect(screen.getByText('1 unsaved change')).toBeInTheDocument();
    await userEvent.type(field('Area'), 'x');
    expect(screen.getByText('2 unsaved changes')).toBeInTheDocument();
    await userEvent.clear(field('City'));
    await userEvent.type(field('City'), 'Chennai');
    expect(screen.getByText('1 unsaved change')).toBeInTheDocument();
  });

  it('discards', async () => {
    sized(200, 200);
    await open();
    await userEvent.type(field('City'), 'x');
    await userEvent.selectOptions(screen.getByLabelText('Category'), 'Spa');
    choose('Upload logo', png());
    await screen.findByText('Uploaded. Save changes to use it.');
    await userEvent.click(screen.getByRole('button', {name: 'Discard'}));
    expect(field('City')).toHaveValue('Chennai');
    expect(field('Category')).toHaveValue(HAIR_ID);
    expect(screen.queryByRole('img', {name: 'New logo'})).not.toBeInTheDocument();
    expect(screen.getByText('No unsaved changes')).toBeInTheDocument();
    expect(api.save).not.toHaveBeenCalled();
  });

  it('disables Discard with no changes and while uploading', async () => {
    sized(1200, 400);
    let finish: (value: unknown) => void = () => {};
    api.complete.mockReturnValue(new Promise((resolve) => (finish = resolve)));
    await open();
    const discard = () => screen.getByRole('button', {name: 'Discard'});
    expect(discard()).toBeDisabled();
    choose('Upload banner', png('banner.png'));
    await waitFor(() => expect(api.complete).toHaveBeenCalled());
    expect(discard()).toBeDisabled();
    finish({ok: true, data: {id: NEW_ID}});
    await waitFor(() => expect(discard()).toBeEnabled());
  });

  it('keeps focus on Save after saving', async () => {
    await open();
    await userEvent.type(field('City'), 'x');
    await userEvent.click(saveButton());
    await screen.findByText('Your shop profile is saved.');
    expect(saveButton()).toHaveFocus();
  });

  it('drops the saved message when the owner edits again', async () => {
    await open();
    await userEvent.type(field('City'), 'x');
    await userEvent.click(saveButton());
    await screen.findByText('Your shop profile is saved.');
    await userEvent.type(field('Area'), 'y');
    expect(screen.queryByText('Your shop profile is saved.')).not.toBeInTheDocument();
  });
});
