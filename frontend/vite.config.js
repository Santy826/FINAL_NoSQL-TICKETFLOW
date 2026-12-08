import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

export default defineConfig({
  plugins: [react()],
  server: {
    // En Docker sobre Windows la carpeta montada no avisa los cambios de archivos;
    // el sondeo hace que Vite detecte las ediciones sin reiniciar el contenedor.
    watch: { usePolling: true, interval: 300 },
  },
});
