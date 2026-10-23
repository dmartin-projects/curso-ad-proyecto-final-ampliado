/** Con lo que vuelve el backend tras vincular: ?vinculada=google o ?error_social=…&proveedor=google */
export interface VueltaVinculacion {
  vinculada?: string;
  codigo?: string;
  proveedor?: string;
}
