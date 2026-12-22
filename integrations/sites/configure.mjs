import {generateKeyPairSync,createPublicKey,createPrivateKey} from 'node:crypto';
import {readFileSync,writeFileSync,mkdirSync,existsSync} from 'node:fs';
import {resolve} from 'node:path';
const [id,keyDirectory]=process.argv.slice(2);
if(!/^appgprj_[A-Za-z0-9]+$/.test(id||"")||!keyDirectory)throw Error("Usage: node configure.mjs <your Site project ID> <private-key-directory outside source checkout>");
const cwd=process.cwd(),keydir=resolve(keyDirectory);
if(keydir===cwd||keydir.startsWith(cwd+"/"))throw Error("Keep the private signing key outside source");
mkdirSync(keydir,{recursive:true,mode:0o700});const keyfile=resolve(keydir,'signing-key.pem');
let publicKey;
if(existsSync(keyfile)){publicKey=createPublicKey(createPrivateKey(readFileSync(keyfile)));}
else{const pair=generateKeyPairSync('ed25519');writeFileSync(keyfile,pair.privateKey.export({type:"pkcs8",format:"pem"}),{mode:0o600,flag:"wx"});publicKey=pair.publicKey;}
const template=readFileSync('worker/index.template.js','utf8');if(!template.includes('__PUBLIC_JWK__'))throw Error("Invalid template");
mkdirSync('.openai',{recursive:true});
writeFileSync('worker/index.js',template.replace('__PUBLIC_JWK__',JSON.stringify(publicKey.export({format:"jwk"}))));
writeFileSync('.openai/hosting.json',JSON.stringify({project_id:id,d1:"DB",capabilities:["mcp"]},null,2)+"\n");
console.log("Configured owner-private Site; runner key remains outside source.");
