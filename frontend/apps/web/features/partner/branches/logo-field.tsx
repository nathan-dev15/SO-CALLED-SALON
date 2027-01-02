'use client';
import {useEffect, useRef, useState, type ChangeEvent} from 'react';
import {createUploader} from '@salon/ui/upload';
import {completeUpload, presignUpload} from '../../uploads/actions';
import {BranchAvatar} from './branch-avatar';
import {LOGO_MAX_BYTES} from './model';
import styles from './branches.module.css';

const {checkFile, performUpload} = createUploader('image');
const FAILED = 'The image could not be uploaded. Try again.';

type Props = {
  branch: {id: string; name: string; logo: string};
  /** The choice waiting to be saved: an upload id, `""` to remove, `undefined` for no change. */
  choice: string | undefined;
  onChoice: (uploadId: string) => void;
  onBusy: (busy: boolean) => void;
  error?: string;
};

/** Uploads the chosen logo straight away; the form attaches it when saved. */
export function LogoField({branch, choice, onChoice, onBusy, error}: Props) {
  const [preview, setPreview] = useState('');
  const [sending, setSending] = useState(false);
  const [problem, setProblem] = useState('');
  const made = useRef<string[]>([]);
  useEffect(() => {
    const addresses = made.current;
    return () => addresses.forEach((address) => URL.revokeObjectURL(address));
  }, []);

  const choose = async (event: ChangeEvent<HTMLInputElement>) => {
    const control = event.currentTarget;
    const file = control.files?.[0];
    if (!file || sending) return;
    setProblem('');
    const checked = checkFile(file);
    if (!checked.ok || file.size > LOGO_MAX_BYTES) {
      control.value = '';
      return setProblem(checked.ok ? 'The logo must be 2 MB or smaller.' : checked.error);
    }
    setSending(true);
    onBusy(true);
    try {
      const result = await performUpload<{id: string}>(file, {presign: presignUpload, complete: completeUpload});
      if (!result.ok) setProblem(result.error);
      else {
        const address = URL.createObjectURL(file);
        made.current.push(address);
        setPreview(address);
        onChoice(result.data.id);
      }
    } catch {
      setProblem(FAILED);
    } finally {
      control.value = ''; // so the same file can be chosen again
      setSending(false);
      onBusy(false);
    }
  };

  const current = choice ?? branch.logo;
  const shown = problem || error;
  return (
    <div role="group" aria-labelledby="branch-logo-label" className={`${styles.field} ${styles.wide}`}>
      <span id="branch-logo-label" className={styles.label}>Logo</span>
      <div className={styles.picker}>
        {choice && preview
          ? <span className={`ui-avatar ${styles.avatarLarge}`}><img src={preview} alt="New logo" /></span>
          : <BranchAvatar id={branch.id} name={branch.name} logo={current} />}
        <label className={`ui-btn ui-btn-outline ${styles.choose}`}>
          {current ? 'Replace' : 'Upload'}<span className="ui-sr-only"> logo</span>
          <input type="file" accept=".jpg,.jpeg,.png,image/jpeg,image/png" className={styles.file} disabled={sending}
            aria-invalid={shown ? true : undefined} aria-describedby="branch-logo-hint" onChange={choose} />
        </label>
        {current && <button type="button" className="ui-btn ui-btn-outline" aria-label="Remove logo" disabled={sending} onClick={() => onChoice('')}>Remove</button>}
      </div>
      <p id="branch-logo-hint" className={styles.hint}>JPG or PNG, up to 2 MB.</p>
      <p role="status" className={styles.hint}>{sending ? 'Uploading…' : ''}</p>
      {shown && <p role="alert" className="ui-field-error">{shown}</p>}
    </div>
  );
}
