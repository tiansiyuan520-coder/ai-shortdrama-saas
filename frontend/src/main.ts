import { ElButton, ElTag } from "element-plus";
import "element-plus/es/components/base/style/css";
import "element-plus/es/components/button/style/css";
import "element-plus/es/components/tag/style/css";
import { createApp } from "vue";

import App from "./App.vue";
import router from "./router";
import { createAppStore } from "./stores";
import "./styles/base.css";

const app = createApp(App);
const pinia = createAppStore();

app.use(pinia);
app.use(router);
app.component("ElButton", ElButton);
app.component("ElTag", ElTag);
app.mount("#app");
