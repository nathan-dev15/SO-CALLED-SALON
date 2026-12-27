/** Next.js compiles these; this only tells the type checker their shape. */
declare module '*.module.css' {
  const classes: Record<string, string>;
  export default classes;
}
