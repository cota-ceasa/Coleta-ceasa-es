// Configuração web do Firebase (Console do Firebase → Configurações do projeto → Seus apps → app Web).
// Não é segredo: quem protege os dados são as regras do Firestore (firestore.rules).
// Enquanto estiver null, o app usa o login local antigo (só neste aparelho).
window.FIREBASE_CONFIG = {
    apiKey: "AIzaSyDvQkOXWcjw6YNOAFslOIs7S7CrOyjOuL0",
    authDomain: "preco-a-vista.firebaseapp.com",
    projectId: "preco-a-vista",
    storageBucket: "preco-a-vista.firebasestorage.app",
    messagingSenderId: "695790509262",
    appId: "1:695790509262:web:a8239f69461aaff44e449f"
};

// WhatsApp do suporte (botão "Esqueci minha senha"), com DDD. Ex.: '27999999999'
window.WHATSAPP_SUPORTE = '27999611600';
