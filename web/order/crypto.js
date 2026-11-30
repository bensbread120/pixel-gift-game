// Seals an order in the buyer's browser so only the shop can open it.
//
// A fresh AES-256-GCM key encrypts the order (its answers and photos), and the
// shop's RSA public key (RSA-OAEP, SHA-256) wraps that key. What's sent is
//   { v: 1, alg, key: wrapped AES key, iv, data: ciphertext }, all base64,
// which tools/order_site.py decrypt() opens with the private key. Works in
// browsers and in Node 20+ (globalThis.crypto), so the flow can be tested
// without a browser.
(function (root) {
  function toBase64(bytes) {
    bytes = new Uint8Array(bytes);
    var s = '';
    for (var i = 0; i < bytes.length; i += 0x8000)
      s += String.fromCharCode.apply(null, bytes.subarray(i, i + 0x8000));
    return btoa(s);
  }

  function pemToBytes(pem) {
    var b64 = pem.replace(/-----[^-]+-----/g, '').replace(/\s+/g, '');
    var bin = atob(b64), out = new Uint8Array(bin.length);
    for (var i = 0; i < bin.length; i++) out[i] = bin.charCodeAt(i);
    return out;
  }

  async function seal(publicKeyPem, payload) {
    var subtle = root.crypto.subtle;
    var pub = await subtle.importKey('spki', pemToBytes(publicKeyPem), { name: 'RSA-OAEP', hash: 'SHA-256' }, false, ['encrypt']);
    var aes = await subtle.generateKey({ name: 'AES-GCM', length: 256 }, true, ['encrypt']);
    var raw = await subtle.exportKey('raw', aes);
    var wrapped = await subtle.encrypt({ name: 'RSA-OAEP' }, pub, raw);
    var iv = root.crypto.getRandomValues(new Uint8Array(12));
    var data = await subtle.encrypt({ name: 'AES-GCM', iv: iv }, aes, new TextEncoder().encode(JSON.stringify(payload)));
    return { v: 1, alg: 'RSA-OAEP-256+A256GCM', key: toBase64(wrapped), iv: toBase64(iv), data: toBase64(data) };
  }

  root.OrderCrypto = { seal: seal };
  if (typeof module !== 'undefined' && module.exports) module.exports = { seal: seal };
})(typeof window !== 'undefined' ? window : globalThis);
