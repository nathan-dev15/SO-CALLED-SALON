import {getHomeConfig, themeCss} from '../../features/marketing/home-config';

// A stylesheet of our own origin, because the Content-Security-Policy forbids inline styles.
export async function GET() {
  const {theme} = await getHomeConfig();
  return new Response(themeCss(theme.accent), {headers: {'Content-Type': 'text/css; charset=utf-8', 'Cache-Control': 'no-cache'}});
}
