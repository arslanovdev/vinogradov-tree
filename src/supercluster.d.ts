// Минимальные типы для supercluster (у пакета нет собственных деклараций).
declare module 'supercluster' {
  interface PointFeature<P> {
    type: 'Feature';
    properties: P;
    geometry: { type: 'Point'; coordinates: [number, number] | number[] };
  }
  interface ClusterProperties { cluster: true; cluster_id: number; point_count: number; }
  interface Options<P, C> {
    radius?: number;
    maxZoom?: number;
    minZoom?: number;
    minPoints?: number;
    extent?: number;
    map?: (props: P) => C;
    reduce?: (accumulated: C, props: C) => void;
  }
  export default class Supercluster<P = Record<string, unknown>, C = Record<string, unknown>> {
    constructor(options?: Options<P, C>);
    load(points: PointFeature<P>[]): this;
    getClusters(bbox: [number, number, number, number], zoom: number): PointFeature<P | (ClusterProperties & C)>[];
    getLeaves(clusterId: number, limit?: number, offset?: number): PointFeature<P>[];
    getClusterExpansionZoom(clusterId: number): number;
  }
}
