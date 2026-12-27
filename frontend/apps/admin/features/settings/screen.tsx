import {readPolicy} from '../fees/read';
import {WaiverToggle} from '../fees/waiver-toggle';
import {ListPage} from '../list/page';
import {mutate} from '../management/actions';
import {authorize, readSettings} from '../management/repository';
import {saveHomeSettings} from './home-actions';
import {HomeSettings} from './home-settings';
import {SettingRow, SettingsMissing, SettingsRules} from './rules';
import styles from './settings.module.css';

export const SETTINGS_HEADING = {title: 'System configuration', lead: 'Booking and sign-in rules, and the look of your public home page.'};

/** The launch waiver lives with the fee policy, so it is read and changed there. */
async function waiverRow(permissions: string[]) {
  if (!permissions.includes('super_admin.fees.read')) return null;
  const {data, canWrite} = await readPolicy();
  return (
    <SettingRow name="Launch fee waiver" value={data ? (data.launch_waiver ? 'On' : 'Off') : 'Unavailable'}>
      {data && canWrite && <WaiverToggle on={data.launch_waiver} />}
    </SettingRow>
  );
}

export async function SettingsScreen() {
  const result = await readSettings('SUPER_ADMIN');
  const {mod, session} = await authorize('SUPER_ADMIN', 'settings');
  const content =
    result.state === 'error' ? <p role="alert" className="ui-card ui-pill-bad">Service unavailable or invalid response. No live data displayed.</p>
    : result.state === 'missing' || !result.row ? <SettingsMissing />
    : (
      <div className={styles.cards}>
        <SettingsRules row={result.row} canWrite={session.permissions.includes(mod.writePermission)} waiver={await waiverRow(session.permissions)} action={mutate.bind(null, 'SUPER_ADMIN', 'settings', 'platform')} />
        <HomeSettings row={result.row} action={saveHomeSettings} />
      </div>
    );
  return <ListPage {...SETTINGS_HEADING}>{content}</ListPage>;
}
