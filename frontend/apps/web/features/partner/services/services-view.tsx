'use client';
import {useState} from 'react';
import {Drawer, money} from '@salon/ui';
import list from '@salon/ui/list.module.css';
import type {Item, ListQuery, ListResult} from '@salon/ui/list/query';
import {setServiceActive} from './actions';
import {ImportServices} from './import-services';
import {ListView, type Column} from './list-view';
import {groupName, SERVICES, type Choices, type Service} from './model';
import {ServiceForm, useOneAtATime} from './service-form';
import styles from './services.module.css';

const COLUMNS: Column[] = [
  {sort: 'name', label: 'Service'},
  {sort: 'category', label: 'Category'},
  {sort: 'price', label: 'Price'},
  {sort: 'duration', label: 'Duration'},
  {sort: 'customer_group', label: 'Customer group'},
  {sort: 'stylists', label: 'Stylists'},
  {sort: 'status', label: 'Status'},
  {label: 'Actions'},
];
// `readServices` has checked every row against the service's shape.
const asService = ({id, values}: Item) => ({...values, id}) as Service;

export function ServicesView({query, result, choices}: {query: ListQuery; result: ListResult; /** `null`: this owner may only look. */ choices: Choices | null}) {
  const [message, setMessage] = useState('');
  return (
    <>
      <p role="status" className="ui-sr-only">{message}</p>
      <ListView cards config={SERVICES} query={query} result={result} columns={choices ? COLUMNS : COLUMNS.slice(0, -1)}
        empty={{title: 'No services yet', body: 'Add the treatments your salon offers so customers can book them.'}}
        row={(item) => <Row key={item.id} service={asService(item)} choices={choices} onSaved={setMessage} />} />
    </>
  );
}

function Row({service, choices, onSaved}: {service: Service; choices: Choices | null; onSaved: (message: string) => void}) {
  const [open, setOpen] = useState(false);
  const label = service.active ? 'Active' : 'Inactive';
  const done = (message: string) => {
    setOpen(false);
    onSaved(message);
  };
  return (
    <tr>
      <td data-label="Service"><strong>{service.name}</strong></td>
      <td data-label="Category">{service.category || '—'}</td>
      <td data-label="Price">{money(service.price)}</td>
      <td data-label="Duration">{service.duration_minutes} min</td>
      <td data-label="Customer group">{groupName(service.customer_group)}</td>
      <td data-label="Stylists">{service.stylists || <span className={styles.nobody}>No stylist, not bookable</span>}</td>
      <td data-label="Status"><span className={list.status} data-status={label}>{label}</span></td>
      {choices && (
        <td data-label="Actions">
          <div className={list.actions}>
            <button type="button" className={list.outline} aria-label={`Edit ${service.name}`} onClick={() => setOpen(true)}>Edit</button>
          </div>
          <Drawer open={open} title={`Edit ${service.name}`} onClose={() => setOpen(false)}>
            <ServiceForm service={service} choices={choices} onSaved={done} />
            <Activation service={service} onSaved={done} />
          </Drawer>
        </td>
      )}
    </tr>
  );
}

/** Services are never deleted, because bookings point at them. Taking one off sale asks first; putting it back does not. */
function Activation({service, onSaved}: {service: Service; onSaved: (message: string) => void}) {
  const {pending, run} = useOneAtATime();
  const [asking, setAsking] = useState(false);
  const [problem, setProblem] = useState('');
  const send = () => run(() => setServiceActive(service.id, !service.active), (result) => (result.ok ? onSaved(result.message) : setProblem(result.message)));
  return (
    <section aria-label="Availability to customers" className={styles.activation}>
      {!service.active ? (
        <>
          <p>Customers cannot book this service.</p>
          <button type="button" className="ui-btn ui-btn-outline" disabled={pending} onClick={send}>{pending ? 'Working…' : 'Activate service'}</button>
        </>
      ) : asking ? (
        <>
          <p>Deactivate {service.name}? Customers can no longer book it. Bookings already made stay, and you can activate it again.</p>
          <div className={styles.buttons}>
            <button type="button" className="ui-btn ui-btn-danger" disabled={pending} onClick={send}>{pending ? 'Working…' : 'Yes, deactivate'}</button>
            <button type="button" autoFocus className="ui-btn ui-btn-outline" disabled={pending} onClick={() => setAsking(false)}>Cancel</button>
          </div>
        </>
      ) : (
        <button type="button" className="ui-btn ui-btn-danger" onClick={() => {setProblem(''); setAsking(true);}}>Deactivate service</button>
      )}
      <p role="status" className={styles.refused}>{problem}</p>
    </section>
  );
}

/** The heading's actions: download the template, upload a sheet, or add one service. */
export function ServiceActions({choices}: {choices: Choices}) {
  return (
    <div className={styles.tools}>
      <a className="ui-btn ui-btn-outline" href="/partner/services/template">Download Excel template</a>
      <ImportServices />
      <AddService choices={choices} />
    </div>
  );
}

/** The heading's button and the panel it opens. */
export function AddService({choices}: {choices: Choices}) {
  const [open, setOpen] = useState(false);
  const [message, setMessage] = useState('');
  return (
    <>
      <button type="button" className={list.add} onClick={() => setOpen(true)}><span aria-hidden="true">+</span> Add service</button>
      <p role="status" className="ui-sr-only">{message}</p>
      <Drawer open={open} title="Add service" onClose={() => setOpen(false)}>
        <ServiceForm choices={choices} onSaved={(saved) => {setOpen(false); setMessage(saved);}} />
      </Drawer>
    </>
  );
}
