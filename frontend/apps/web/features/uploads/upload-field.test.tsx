import {render, screen, waitFor} from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import {describe, expect, it, vi} from 'vitest';
import type {UploadSummary} from './model';
import {UploadField} from './upload-field';
import {performUpload} from './upload-client';

// The component is only the glue: the upload itself is tested in upload-client.test.ts.
vi.mock('./upload-client', () => ({performUpload: vi.fn()}));
// `actions.ts` is 'use server' and reads cookies; the component only passes the functions along.
vi.mock('./actions', () => ({presignUpload: vi.fn(), completeUpload: vi.fn()}));

const summary: UploadSummary = {
  id: '7f1d6b9e-0c2a-4f1a-9f3a-2b1c5d4e6a70',
  original_name: 'portrait.png',
  content_type: 'image/png',
  size: 1024,
  created_at: '2026-12-25T08:00:00Z',
};

const png = () => new File(['not really a png'], 'portrait.png', {type: 'image/png'});

describe('the upload field', () => {
  it('reports success and hands the finished file to its parent', async () => {
    vi.mocked(performUpload).mockResolvedValue({ok: true, data: summary});
    const onUploaded = vi.fn();
    render(<UploadField onUploaded={onUploaded} />);

    await userEvent.upload(screen.getByLabelText('Upload an image or PDF'), png());

    expect(await screen.findByRole('status')).toHaveTextContent('Uploaded.');
    expect(onUploaded).toHaveBeenCalledWith(summary);
  });

  it('shows the refusal and tells the parent nothing', async () => {
    vi.mocked(performUpload).mockResolvedValue({ok: false, error: 'That file is larger than 5 MB.'});
    const onUploaded = vi.fn();
    render(<UploadField onUploaded={onUploaded} />);

    await userEvent.upload(screen.getByLabelText('Upload an image or PDF'), png());

    expect(await screen.findByRole('status')).toHaveTextContent('That file is larger than 5 MB.');
    expect(onUploaded).not.toHaveBeenCalled();
  });

  it('takes one file at a time: the input is disabled until the upload settles', async () => {
    let finish = (_: {ok: true; data: UploadSummary}) => {};
    vi.mocked(performUpload).mockReturnValue(new Promise(resolve => void (finish = resolve)));
    render(<UploadField />);
    const input = screen.getByLabelText('Upload an image or PDF');

    await userEvent.upload(input, png());
    expect(input).toBeDisabled();
    expect(screen.getByRole('status')).toHaveTextContent('Uploading…');

    finish({ok: true, data: summary});
    await waitFor(() => expect(input).toBeEnabled());
    expect(performUpload).toHaveBeenCalledOnce();
  });

  it('accepts only the file types the backend allows', () => {
    render(<UploadField />);
    const accept = screen.getByLabelText('Upload an image or PDF').getAttribute('accept') ?? '';
    for (const allowed of ['.jpg', '.jpeg', '.png', '.pdf', 'image/jpeg', 'image/png', 'application/pdf']) {
      expect(accept).toContain(allowed);
    }
    expect(accept).not.toContain('image/*');
  });

  it('uses no inline style, which the production CSP would block', async () => {
    vi.mocked(performUpload).mockResolvedValue({ok: false, error: 'Something went wrong.'});
    const {container} = render(<UploadField />);
    await userEvent.upload(screen.getByLabelText('Upload an image or PDF'), png());

    await screen.findByRole('status');
    expect(container.querySelector('[style]')).toBeNull();
  });
});
