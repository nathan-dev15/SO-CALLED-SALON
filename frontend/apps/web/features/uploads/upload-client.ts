// This app's uploads, using the shared flow in @salon/ui/upload.
import {createUploader} from '@salon/ui/upload';

export {MAX_UPLOAD_BYTES} from '@salon/ui/upload';
export const {checkFile, performUpload} = createUploader('document');
