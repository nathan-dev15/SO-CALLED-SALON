/**
 * The Content-Security-Policy has no `unsafe-inline` for styles, so a `style` attribute in server markup is dropped.
 * A value only known at run time is set through the CSS object model instead, which the policy allows.
 */
export const cssProps = (values: Record<string, string>) => (element: HTMLElement | null) => {
  if (element) for (const [name, value] of Object.entries(values)) element.style.setProperty(name, value);
};
