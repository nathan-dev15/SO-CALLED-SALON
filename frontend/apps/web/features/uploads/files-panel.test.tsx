import {render, screen} from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import {describe, expect, it, vi} from 'vitest';
import {uploadDownloadUrl} from './actions';
import {FilesPanel} from './files-panel';
import type {UploadSummary} from './model';
import {performUpload} from './upload-client';

vi.mock('./actions', () => ({presignUpload: vi.fn(), completeUpload: vi.fn(), uploadDownloadUrl: vi.fn()}));
vi.mock('./upload-client', () => ({performUpload: vi.fn()}));

const file = (over: Partial<UploadSummary> = {}): UploadSummary => ({
  id: '7f1d6b9e-0c2a-4f1a-9f3a-2b1c5d4e6a70',
  original_name: 'reference.png',
  content_type: 'image/png',
  size: 2048,
  created_at: '2026-12-25T04:30:00Z',
  ...over,
});

const png = () => new File(['bytes'], 'form.pdf', {type: 'application/pdf'});

describe('the files panel', () => {
  it('lists each file with its size and the time it arrived, in India time', () => {
    render(<FilesPanel initial={[file()]} />);
    const item = screen.getByRole('listitem');
    expect(item).toHaveTextContent('reference.png');
    expect(item).toHaveTextContent('2 KB');
    expect(item).toHaveTextContent('25 Dec 2026, 10:00 am');
    // The button says which file it downloads, for anyone reading the page by its labels alone.
    expect(screen.getByRole('button', {name: 'Download reference.png'})).toBeInTheDocument();
  });

  it('says plainly when there is nothing yet, and still offers the field', () => {
    render(<FilesPanel initial={[]} />);
    expect(screen.getByText('You have not uploaded anything yet.')).toBeInTheDocument();
    expect(screen.getByLabelText('Upload an image or PDF')).toBeInTheDocument();
  });

  it('puts a newly uploaded file at the top of the list', async () => {
    const fresh = file({id: '1a2b3c4d-5e6f-4a7b-8c9d-0e1f2a3b4c5d', original_name: 'form.pdf'});
    vi.mocked(performUpload).mockResolvedValue({ok: true, data: fresh});
    render(<FilesPanel initial={[file()]} />);

    await userEvent.upload(screen.getByLabelText('Upload an image or PDF'), png());

    const names = (await screen.findAllByRole('listitem')).map(item => item.textContent);
    expect(names[0]).toContain('form.pdf');
    expect(names[1]).toContain('reference.png');
  });

  it('opens the signed link the backend returns, in a new tab with no opener', async () => {
    const open = vi.spyOn(window, 'open').mockReturnValue(null);
    vi.mocked(uploadDownloadUrl).mockResolvedValue({ok: true, data: {url: 'https://s3.test/signed'}});
    render(<FilesPanel initial={[file()]} />);

    await userEvent.click(screen.getByRole('button', {name: /Download/}));

    expect(uploadDownloadUrl).toHaveBeenCalledWith('7f1d6b9e-0c2a-4f1a-9f3a-2b1c5d4e6a70');
    expect(open).toHaveBeenCalledWith('https://s3.test/signed', '_blank', 'noopener,noreferrer');
  });

  it('shows a refused download instead of opening anything', async () => {
    const open = vi.spyOn(window, 'open').mockReturnValue(null);
    vi.mocked(uploadDownloadUrl).mockResolvedValue({
      ok: false,
      error: 'We could not find that file. It may have been removed.',
    });
    render(<FilesPanel initial={[file()]} />);

    await userEvent.click(screen.getByRole('button', {name: /Download/}));

    expect(await screen.findByRole('alert')).toHaveTextContent('We could not find that file.');
    expect(open).not.toHaveBeenCalled();
  });

  it('uses no inline style, which the production CSP would block', () => {
    const {container} = render(<FilesPanel initial={[file()]} />);
    expect(container.querySelector('[style]')).toBeNull();
  });
});
