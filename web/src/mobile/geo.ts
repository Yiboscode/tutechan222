// D21: coordinate helpers. Amap uses GCJ-02 and "lng,lat" order in URIs.
export type CoordSystem = 'wgs84' | 'gcj02';

const PI = Math.PI;
const A = 6378245.0;
const EE = 0.00669342162296594323;
const outOfChina = (lat: number, lng: number) => lng < 72.004 || lng > 137.8347 || lat < 0.8293 || lat > 55.8271;

const transformLat = (x: number, y: number) => {
  let ret = -100.0 + 2.0 * x + 3.0 * y + 0.2 * y * y + 0.1 * x * y + 0.2 * Math.sqrt(Math.abs(x));
  ret += (20.0 * Math.sin(6.0 * x * PI) + 20.0 * Math.sin(2.0 * x * PI)) * 2.0 / 3.0;
  ret += (20.0 * Math.sin(y * PI) + 40.0 * Math.sin(y / 3.0 * PI)) * 2.0 / 3.0;
  ret += (160.0 * Math.sin(y / 12.0 * PI) + 320 * Math.sin(y * PI / 30.0)) * 2.0 / 3.0;
  return ret;
};
const transformLng = (x: number, y: number) => {
  let ret = 300.0 + x + 2.0 * y + 0.1 * x * x + 0.1 * x * y + 0.1 * Math.sqrt(Math.abs(x));
  ret += (20.0 * Math.sin(6.0 * x * PI) + 20.0 * Math.sin(2.0 * x * PI)) * 2.0 / 3.0;
  ret += (20.0 * Math.sin(x * PI) + 40.0 * Math.sin(x / 3.0 * PI)) * 2.0 / 3.0;
  ret += (150.0 * Math.sin(x / 12.0 * PI) + 300.0 * Math.sin(x / 30.0 * PI)) * 2.0 / 3.0;
  return ret;
};

export function wgs84ToGcj02(latitude: number, longitude: number) {
  if (outOfChina(latitude, longitude)) return { latitude, longitude };
  let dLat = transformLat(longitude - 105.0, latitude - 35.0);
  let dLng = transformLng(longitude - 105.0, latitude - 35.0);
  const radLat = latitude / 180.0 * PI;
  let magic = Math.sin(radLat);
  magic = 1 - EE * magic * magic;
  const sqrtMagic = Math.sqrt(magic);
  dLat = (dLat * 180.0) / ((A * (1 - EE)) / (magic * sqrtMagic) * PI);
  dLng = (dLng * 180.0) / (A / sqrtMagic * Math.cos(radLat) * PI);
  return { latitude: latitude + dLat, longitude: longitude + dLng };
}

/** Convert stored coordinate to GCJ-02 based on its recorded system. */
export function toGcj02(point: { latitude: number; longitude: number }, system?: CoordSystem | null) {
  if (system === 'wgs84') return wgs84ToGcj02(point.latitude, point.longitude);
  return { latitude: point.latitude, longitude: point.longitude };
}

/** Amap navigation URI: "lng,lat" (longitude first). */
export function amapNavigationUri(
  target: { latitude: number; longitude: number },
  system?: CoordSystem | null,
  origin?: { latitude: number; longitude: number } | null,
  originSystem?: CoordSystem | null,
) {
  const t = toGcj02(target, system);
  const parts = [`to=${t.longitude.toFixed(6)},${t.latitude.toFixed(6)}`, 'mode=car', 'policy=1'];
  if (origin) {
    const o = toGcj02(origin, originSystem);
    parts.push(`from=${o.longitude.toFixed(6)},${o.latitude.toFixed(6)}`);
  }
  return `https://uri.amap.com/navigation?${parts.join('&')}`;
}