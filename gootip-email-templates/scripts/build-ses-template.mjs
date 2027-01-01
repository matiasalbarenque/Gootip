import { mkdir, readFile, writeFile } from 'node:fs/promises';

const output = new URL('../dist/', import.meta.url);
const templateName = 'cms-sign-in-code';
const subject = 'Your Gootip sign-in code';
const [html, text] = await Promise.all([
  readFile(new URL(`${templateName}.html`, output), 'utf8'),
  readFile(new URL(`${templateName}.txt`, output), 'utf8'),
]);

for (const [format, body] of Object.entries({ HTML: html, text })) {
  if (!body.includes('{{otp}}') || !body.includes('This code expires in five minutes.')) {
    throw new Error(`The ${format} body must preserve the OTP placeholder and expiry guidance.`);
  }
  if (/\b\d{6}\b/.test(format === 'HTML' ? body.replace(/<[^>]*>/g, '') : body)) {
    throw new Error(`The ${format} body must not contain a sample OTP.`);
  }
}

const template = {
  TemplateName: templateName,
  TemplateContent: { Subject: subject, Html: html, Text: text },
};

await mkdir(new URL('auth/', output), { recursive: true });
await writeFile(
  new URL(`auth/${templateName}.json`, output),
  `${JSON.stringify(template, null, 2)}\n`,
);
