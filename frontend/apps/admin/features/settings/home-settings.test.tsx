import {render, screen, waitFor} from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import {beforeEach, describe, expect, it, vi} from 'vitest';
import {HomeSettings} from './home-settings';
import {performUpload} from '../uploads/upload-client';

vi.mock('../uploads/actions', () => ({presignUpload: vi.fn(), completeUpload: vi.fn()}));
vi.mock('../uploads/upload-client', () => ({performUpload: vi.fn()}));

const row = {id: 'platform', values: {home_snow_enabled: true, home_theme_accent: '#d9f76e', home_hero_style: 'dark', home_promo_banner_upload_id: 'banner1'}};
const bannerId = (container: HTMLElement) => container.querySelector<HTMLInputElement>('input[name="home_promo_banner_upload_id"]')?.value;

beforeEach(() => {
  vi.mocked(performUpload).mockResolvedValue({ok: true, data: {id: 'banner2', original_name: 'promo.png', content_type: 'image/png', size: 2048, created_at: '2026-12-24T00:00:00Z'}});
});

describe('home page settings', () => {
  it('shows the stored snow, accent, hero and banner values', () => {
    render(<HomeSettings row={row} action={vi.fn(async () => 'Saved.')} />);
    expect(screen.getByRole('checkbox', {name: /Snow effect/})).toBeChecked();
    expect(screen.getByLabelText('Accent colour')).toHaveValue('#d9f76e');
    expect(screen.getByLabelText('Hero style')).toHaveValue('dark');
    expect(screen.getByText('Banner set')).toBeInTheDocument();
    expect(screen.getByRole('img', {name: 'Current promo banner'})).toHaveAttribute('src', '/public/uploads/banner1');
  });

  it('blocks the save and shows an alert when the accent is not a hex colour', async () => {
    const action = vi.fn(async () => 'Saved.');
    render(<HomeSettings row={row} action={action} />);
    await userEvent.clear(screen.getByLabelText('Accent colour'));
    await userEvent.type(screen.getByLabelText('Accent colour'), 'zzz');
    await userEvent.click(screen.getByRole('button', {name: 'Save home page'}));
    expect(screen.getByRole('alert')).toHaveTextContent(/hex colour/);
    expect(action).not.toHaveBeenCalled();
  });

  it('saves the home fields through the bound action', async () => {
    const action = vi.fn(async (_previous: string, _form: FormData) => 'Saved.');
    render(<HomeSettings row={row} action={action} />);
    await userEvent.click(screen.getByRole('button', {name: 'Save home page'}));
    await waitFor(() => expect(action).toHaveBeenCalled());
    expect(Object.fromEntries(action.mock.lastCall![1])).toMatchObject({
      home_snow_enabled: 'on',
      home_theme_accent: '#d9f76e',
      home_hero_style: 'dark',
      home_promo_banner_upload_id: 'banner1',
    });
  });

  it('uploads a new banner through the shared flow and keeps its returned id', async () => {
    const {container} = render(<HomeSettings row={{id: 'platform', values: {home_theme_accent: '#fff', home_hero_style: 'light'}}} action={vi.fn(async () => 'Saved.')} />);
    expect(screen.getByText('No banner')).toBeInTheDocument();
    const file = new File(['bytes'], 'promo.png', {type: 'image/png'});
    await userEvent.upload(screen.getByLabelText('Upload a new banner'), file);
    await waitFor(() => expect(performUpload).toHaveBeenCalled());
    expect(await screen.findByText('Banner set')).toBeInTheDocument();
    expect(bannerId(container)).toBe('banner2');
    expect(screen.getByText(/Save to publish/)).toBeInTheDocument();
  });

  it('clears the banner id when Remove is pressed', async () => {
    const {container} = render(<HomeSettings row={row} action={vi.fn(async () => 'Saved.')} />);
    expect(bannerId(container)).toBe('banner1');
    await userEvent.click(screen.getByRole('button', {name: 'Remove'}));
    expect(bannerId(container)).toBe('');
    expect(screen.getByText('No banner')).toBeInTheDocument();
    expect(screen.queryByRole('img', {name: 'Current promo banner'})).not.toBeInTheDocument();
    expect(container.querySelector('[style]')).toBeNull();
  });
});
