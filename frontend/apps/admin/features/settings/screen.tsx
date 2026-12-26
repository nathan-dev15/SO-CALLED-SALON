import {ListPage} from '../list/page';
import {mutate} from '../management/actions';
import {readSettings} from '../management/repository';
import {saveHomeSettings} from './home-actions';
import {HomeSettings} from './home-settings';
import styles from './settings.module.css';
import {SettingsForm, SettingsMissing} from './settings-form';

export const SETTINGS_HEADING = {title: 'Platform settings', lead: 'Booking and sign-in rules, and the look of your public home page.'};

export async function SettingsScreen() {
  const result = await readSettings('SUPER_ADMIN');
  const content =
    result.state === 'error' ? null
    : result.state === 'missing' || !result.row ? <SettingsMissing />
    : (
      <div className={styles.cards}>
        <SettingsForm row={result.row} action={mutate.bind(null, 'SUPER_ADMIN', 'settings', 'platform')} />
        <HomeSettings row={result.row} action={saveHomeSettings} />
      </div>
    );
  return <ListPage {...SETTINGS_HEADING}>{content}</ListPage>;
}
