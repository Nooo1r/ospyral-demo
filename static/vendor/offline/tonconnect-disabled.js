/* Offline adapter: preserves the source wallet controls without real connections. */
window.TON_CONNECT_UI = {
  TonConnectUI: class {
    constructor() { this.connectionRestored = Promise.resolve(false); }
    onStatusChange() { return () => {}; }
    setConnectRequestParameters() {}
    async openModal() { throw new Error('Подключение кошельков отключено в демо'); }
    async disconnect() {}
  }
};
