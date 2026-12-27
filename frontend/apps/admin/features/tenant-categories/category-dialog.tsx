'use client';
import {startTransition, useActionState, useState, type ChangeEvent, type FormEvent} from 'react';
import {Drawer, type ActionResult} from '@salon/ui';
import type {Item} from '../list/query';
import {completeUpload, presignUpload} from '../uploads/actions';
import {performUpload} from '../uploads/upload-client';
import {saveCategory} from './actions';
import {STATES} from './query';

const initial: ActionResult = {ok: false, message: ''};

/** A button and the pop-up it opens: a new category without `item`, otherwise that category. */
export function CategoryDialog({item, className}: {item?: Item; className?: string | undefined}) {
  const [open, setOpen] = useState(false);
  return (
    <>
      <button type="button" className={className} aria-label={item ? `Edit ${item.values.name}` : undefined} onClick={() => setOpen(true)}>
        {item ? 'Edit' : <><span aria-hidden="true">+ </span>Add category</>}
      </button>
      <Drawer className="ui-modal" open={open} title={item ? 'Edit category' : 'Add a category'} onClose={() => setOpen(false)}>
        <CategoryForm item={item} onCancel={() => setOpen(false)} />
      </Drawer>
    </>
  );
}

function CategoryForm({item, onCancel}: {item: Item | undefined; onCancel: () => void}) {
  const [result, submit, pending] = useActionState(saveCategory.bind(null, item?.id), initial);
  const [imageId, setImageId] = useState(String(item?.values.image_upload_id ?? ''));
  const [uploadStatus, setUploadStatus] = useState('');
  const [uploading, setUploading] = useState(false);

  async function onPick(event: ChangeEvent<HTMLInputElement>) {
    const input = event.target;
    const file = input.files?.[0];
    if (!file) return;
    setUploading(true);
    setUploadStatus('Uploading…');
    const uploaded = await performUpload(file, {presign: presignUpload, complete: completeUpload});
    setUploading(false);
    input.value = '';
    if (uploaded.ok) setImageId(uploaded.data.id);
    setUploadStatus(uploaded.ok ? 'Uploaded. Save to publish it.' : uploaded.error);
  }

  // Submitting from onSubmit keeps the typed values when a save fails.
  const save = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    const data = new FormData(event.currentTarget);
    startTransition(() => submit(data));
  };
  // A new category that was saved stays on screen with its message; a second press would add it again.
  const added = !item && result.ok;
  return (
    <form action={submit} onSubmit={save} aria-label={item ? 'Edit category' : 'Add a category'} className="grid gap-3">
      <label className="grid gap-1 text-sm">Category name<input name="name" required maxLength={60} defaultValue={String(item?.values.name ?? '')} className="ui-chip" /></label>
      <label className="grid gap-1 text-sm">Order<input name="position" type="number" min="0" max="9999" step="1" required={Boolean(item)} defaultValue={String(item?.values.position ?? '')} placeholder="After the last one" className="ui-chip" /></label>
      <label className="grid gap-1 text-sm">Status
        <select name="active" defaultValue={String(item?.values.active ?? true)} className="ui-chip">
          <option value="true">{STATES.active}</option>
          <option value="false">{STATES.inactive}</option>
        </select>
      </label>
      <div className="grid gap-1 text-sm">
        <label className="grid gap-1">Home page image
          <input type="file" accept=".jpg,.jpeg,.png,image/jpeg,image/png" disabled={uploading} onChange={onPick} className="ui-chip" />
        </label>
        <span className="ui-muted">A JPEG or PNG up to 5 MB. Only categories with an image show on the home page.</span>
        <input type="hidden" name="image_upload_id" value={imageId} readOnly />
        {imageId && (
          <div className="flex items-center gap-3">
            {/* eslint-disable-next-line @next/next/no-img-element */}
            <img src={`/public/uploads/${imageId}`} alt="Category image" className="h-20 w-28 rounded-xl border border-[color:var(--line)] object-cover" />
            <button type="button" className="ui-btn ui-btn-outline" onClick={() => { setImageId(''); setUploadStatus('Image removed. Save to apply.'); }}>Remove image</button>
          </div>
        )}
        {uploadStatus && <p role="status">{uploadStatus}</p>}
      </div>
      <div className="flex flex-wrap justify-end gap-2">
        <button type="button" className="ui-btn ui-btn-outline" onClick={onCancel}>{result.ok ? 'Close' : 'Cancel'}</button>
        <button disabled={pending || uploading || added} className="ui-btn ui-btn-primary">{pending ? 'Saving…' : item ? 'Save' : 'Add category'}</button>
      </div>
      <p role="status">{result.message}</p>
    </form>
  );
}
