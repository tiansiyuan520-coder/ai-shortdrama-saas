import { createApp } from "vue";

import App from "./App.vue";
import "./design-system/components.css";
import "./design-system/tokens.css";
import router from "./router";
import { createAppStore } from "./stores";
import "./styles/base.css";

const app = createApp(App);
const pinia = createAppStore();

app.use(pinia);
app.use(router);
app.mount("#app");
