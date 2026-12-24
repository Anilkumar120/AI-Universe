/* eslint @next/next/no-img-element: off -- the reference image is served by the authenticated same-origin API proxy. */
"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import * as THREE from "three";

type Props = {
  prompt: string;
  referenceImageUrl?: string;
  onSaved: (uploadId: string) => Promise<void> | void;
  durationSeconds?: number;
  fps?: number;
  aspectRatio?: "16:9" | "9:16" | "1:1" | "4:5" | "4:3";
  quality?: "sd" | "hd" | "full-hd" | "hdr-style";
};

type Phase = "loading" | "ready" | "recording" | "saving" | "error";

function makeMaterial(color: number, roughness = 0.68, metalness = 0) {
  return new THREE.MeshStandardMaterial({ color, roughness, metalness });
}

function addSegment(parent: THREE.Group, start: THREE.Vector3, end: THREE.Vector3, radius: number, material: THREE.Material) {
  const direction = new THREE.Vector3().subVectors(end, start);
  const length = direction.length();
  const mesh = new THREE.Mesh(new THREE.CapsuleGeometry(radius, Math.max(0.01, length - radius * 2), 3, 7), material);
  mesh.position.copy(start).add(end).multiplyScalar(0.5);
  mesh.quaternion.setFromUnitVectors(new THREE.Vector3(0, 1, 0), direction.normalize());
  mesh.castShadow = false;
  parent.add(mesh);
  return mesh;
}

function createHanuman(scene: THREE.Scene, prompt: string) {
  const lower = prompt.toLowerCase();
  const root = new THREE.Group();
  scene.add(root);
  const blueSkin = lower.includes("blue skin") || lower.includes("blue-skinned") || lower.includes("neela rang");
  const darkSkin = lower.includes("dark skin") || lower.includes("deep brown");
  const skin = makeMaterial(blueSkin ? 0x477db7 : darkSkin ? 0x74452f : 0xb9683d);
  const warmSkin = makeMaterial(blueSkin ? 0x78a8d8 : darkSkin ? 0x996447 : 0xd18a55);
  const clothColor = lower.includes("white dhoti") || lower.includes("safed dhoti") ? 0xe8e3d2 : lower.includes("blue dhoti") || lower.includes("neeli dhoti") ? 0x2c55a4 : lower.includes("green dhoti") || lower.includes("hari dhoti") ? 0x2f8652 : lower.includes("yellow dhoti") || lower.includes("peeli dhoti") ? 0xe9b934 : 0xb92722;
  const cloth = makeMaterial(clothColor, 0.82);
  const sash = makeMaterial(lower.includes("blue sash") ? 0x427bd0 : 0xf18c32, 0.78);
  const gold = makeMaterial(0xe3ad3b, 0.3, 0.68);
  const goldLight = new THREE.MeshStandardMaterial({ color: 0xffdc78, emissive: 0x8c4f0b, emissiveIntensity: 0.35, metalness: 0.62, roughness: 0.24 });
  const dark = makeMaterial(0x2b1715, 0.4);
  const white = new THREE.MeshBasicMaterial({ color: 0xfff3d9 });

  const torso = new THREE.Mesh(new THREE.CapsuleGeometry(0.43, 0.78, 4, 9), warmSkin);
  torso.position.set(0, 1.45, 0);
  torso.scale.set(1.02, 1.04, 0.84);
  root.add(torso);

  const dhoti = new THREE.Mesh(new THREE.CylinderGeometry(0.48, 0.65, 0.66, 9, 1), cloth);
  dhoti.position.set(0, 0.72, 0);
  root.add(dhoti);
  const waist = new THREE.Mesh(new THREE.TorusGeometry(0.45, 0.055, 5, 16), gold);
  waist.rotation.x = Math.PI / 2;
  waist.position.y = 1.02;
  root.add(waist);

  addSegment(root, new THREE.Vector3(-0.23, 0.55, 0), new THREE.Vector3(-0.3, 0.08, 0.05), 0.13, skin);
  addSegment(root, new THREE.Vector3(0.23, 0.55, 0), new THREE.Vector3(0.31, 0.08, 0.05), 0.13, skin);
  for (const x of [-0.3, 0.31]) {
    const foot = new THREE.Mesh(new THREE.SphereGeometry(0.2, 8, 6), skin);
    foot.scale.set(1.2, 0.52, 1.65);
    foot.position.set(x, 0.06, 0.12);
    root.add(foot);
  }

  addSegment(root, new THREE.Vector3(-0.37, 1.75, 0), new THREE.Vector3(-0.64, 1.25, 0.02), 0.14, skin);
  addSegment(root, new THREE.Vector3(-0.64, 1.25, 0.02), new THREE.Vector3(-0.51, 1.03, 0.12), 0.115, skin);
  const leftPalm = new THREE.Mesh(new THREE.SphereGeometry(0.13, 8, 6), warmSkin);
  leftPalm.position.set(-0.51, 0.99, 0.13); root.add(leftPalm);

  const rightArm = new THREE.Group();
  rightArm.position.set(0.34, 1.75, 0);
  root.add(rightArm);
  addSegment(rightArm, new THREE.Vector3(0, 0, 0), new THREE.Vector3(0.33, 0.34, 0.02), 0.14, skin);
  addSegment(rightArm, new THREE.Vector3(0.33, 0.34, 0.02), new THREE.Vector3(0.48, 0.58, 0.02), 0.11, skin);
  const hand = new THREE.Mesh(new THREE.SphereGeometry(0.13, 8, 6), warmSkin);
  hand.position.set(0.49, 0.59, 0.02); rightArm.add(hand);

  // Monkey-like head, muzzle, ears, eyes and tilak.
  const head = new THREE.Group();
  head.position.set(0, 2.32, 0.02);
  root.add(head);
  const skull = new THREE.Mesh(new THREE.SphereGeometry(0.45, 12, 10), warmSkin);
  skull.scale.set(1, 1.08, 0.82); head.add(skull);
  for (const x of [-0.43, 0.43]) {
    const ear = new THREE.Mesh(new THREE.SphereGeometry(0.18, 8, 6), skin);
    ear.scale.set(0.7, 1.25, 0.45); ear.position.set(x, 0.03, -0.02); head.add(ear);
  }
  const muzzle = new THREE.Mesh(new THREE.SphereGeometry(0.24, 10, 7), makeMaterial(0xe1ad83));
  muzzle.scale.set(1.25, 0.7, 0.85); muzzle.position.set(0, -0.19, 0.31); head.add(muzzle);
  const nose = new THREE.Mesh(new THREE.SphereGeometry(0.07, 8, 6), skin);
  nose.position.set(0, -0.1, 0.51); head.add(nose);
  for (const x of [-0.17, 0.17]) {
    const eye = new THREE.Mesh(new THREE.SphereGeometry(0.055, 8, 6), white);
    eye.position.set(x, 0.07, 0.36); head.add(eye);
    const pupil = new THREE.Mesh(new THREE.SphereGeometry(0.026, 7, 5), dark);
    pupil.position.set(x, 0.065, 0.407); head.add(pupil);
    const brow = new THREE.Mesh(new THREE.BoxGeometry(0.17, 0.035, 0.035), dark);
    brow.position.set(x, 0.16, 0.35); brow.rotation.z = x < 0 ? -0.12 : 0.12; head.add(brow);
  }
  const tilak = new THREE.Mesh(new THREE.ConeGeometry(0.055, 0.2, 3), new THREE.MeshBasicMaterial({ color: 0xffe9c4 }));
  tilak.position.set(0, 0.29, 0.36); head.add(tilak);
  const tilakDot = new THREE.Mesh(new THREE.SphereGeometry(0.035, 6, 5), new THREE.MeshBasicMaterial({ color: 0xc72f28 }));
  tilakDot.position.set(0, 0.16, 0.385); head.add(tilakDot);

  // Crown with a central jewel.
  const crown = new THREE.Group(); crown.position.y = 0.42; head.add(crown);
  if (lower.includes("no crown") || lower.includes("without crown")) crown.visible = false;
  const crownBase = new THREE.Mesh(new THREE.CylinderGeometry(0.43, 0.48, 0.13, 10), gold); crownBase.position.y = 0.02; crown.add(crownBase);
  const crownBody = new THREE.Mesh(new THREE.ConeGeometry(0.4, 0.65, 8), gold); crownBody.position.y = 0.36; crown.add(crownBody);
  const crownBand = new THREE.Mesh(new THREE.TorusGeometry(0.42, 0.045, 5, 12), goldLight); crownBand.rotation.x = Math.PI / 2; crownBand.position.y = 0.13; crown.add(crownBand);
  const jewel = new THREE.Mesh(new THREE.OctahedronGeometry(0.105, 0), new THREE.MeshStandardMaterial({ color: 0xc52e42, emissive: 0x52101c, emissiveIntensity: 0.5, metalness: 0.3 }));
  jewel.position.set(0, 0.43, 0.34); crown.add(jewel);

  // Necklace and arm bands.
  const necklace = new THREE.Mesh(new THREE.TorusGeometry(0.3, 0.035, 5, 16, Math.PI), goldLight);
  necklace.position.set(0, 1.91, 0.26); necklace.rotation.z = Math.PI; root.add(necklace);
  for (const x of [-0.39, 0.39]) {
    const band = new THREE.Mesh(new THREE.TorusGeometry(0.14, 0.035, 5, 12), gold);
    band.rotation.y = Math.PI / 2; band.position.set(x, 1.71, 0); root.add(band);
  }

  // Curved tail rising behind the left shoulder.
  const tailCurve = new THREE.CatmullRomCurve3([
    new THREE.Vector3(-0.27, 0.84, -0.22), new THREE.Vector3(-0.82, 0.92, -0.28),
    new THREE.Vector3(-0.93, 1.45, -0.25), new THREE.Vector3(-0.78, 1.78, -0.24),
    new THREE.Vector3(-0.55, 1.9, -0.23),
  ]);
  const tail = new THREE.Mesh(new THREE.TubeGeometry(tailCurve, 16, 0.065, 6, false), skin); root.add(tail);
  const tailTip = new THREE.Mesh(new THREE.SphereGeometry(0.1, 7, 5), skin); tailTip.position.set(-0.55, 1.9, -0.23); root.add(tailTip);

  // Golden gada in the raised right hand.
  const gada = new THREE.Group(); gada.position.set(0.82, 2.45, 0.06); gada.rotation.z = -0.16; root.add(gada);
  const handle = new THREE.Mesh(new THREE.CylinderGeometry(0.035, 0.045, 0.95, 7), goldLight); handle.position.y = -0.26; gada.add(handle);
  const grip = new THREE.Mesh(new THREE.TorusGeometry(0.075, 0.025, 5, 10), gold); grip.position.y = -0.62; gada.add(grip);
  const mace = new THREE.Mesh(new THREE.SphereGeometry(0.25, 10, 8), gold); mace.position.y = 0.35; mace.scale.set(1, 1.08, 1); gada.add(mace);
  const maceRidge = new THREE.Mesh(new THREE.TorusGeometry(0.2, 0.026, 5, 10), goldLight); maceRidge.position.y = 0.35; maceRidge.rotation.x = Math.PI / 2; gada.add(maceRidge);
  const maceTop = new THREE.Mesh(new THREE.ConeGeometry(0.1, 0.18, 7), goldLight); maceTop.position.y = 0.59; gada.add(maceTop);

  const auraColor = lower.includes("blue aura") || lower.includes("neela prakash") ? 0x72baff : lower.includes("purple aura") ? 0xb58aff : lower.includes("red aura") ? 0xff6a57 : lower.includes("green aura") ? 0x70e39a : 0xffcb63;
  const aura = new THREE.Mesh(new THREE.TorusGeometry(1.0, 0.035, 6, 48), new THREE.MeshBasicMaterial({ color: auraColor, transparent: true, opacity: 0.8 }));
  aura.position.set(0, 1.95, -0.48); root.add(aura);
  const auraOuter = new THREE.Mesh(new THREE.TorusGeometry(1.2, 0.012, 4, 48), new THREE.MeshBasicMaterial({ color: auraColor, transparent: true, opacity: 0.48 }));
  auraOuter.position.set(0, 1.95, -0.49); root.add(auraOuter);

  if (lower.includes("without gada") || lower.includes("no gada")) gada.visible = false;
  if (lower.includes("no aura") || lower.includes("without aura")) { aura.visible = false; auraOuter.visible = false; }
  return { root, head, gada, aura, auraOuter };
}

function has(prompt: string, words: string[]) {
  const lower = prompt.toLowerCase();
  return words.some((word) => lower.includes(word));
}

function createAnimalHero(scene: THREE.Scene, prompt: string) {
  const lower = prompt.toLowerCase();
  const elephant = lower.includes("elephant");
  const tiger = lower.includes("tiger");
  const lion = lower.includes("lion");
  const furColor = elephant ? 0x8d999d : tiger ? 0xd68b3d : lion ? 0xb77b3e : 0x94785d;
  const fur = makeMaterial(furColor); const light = makeMaterial(elephant ? 0xbcc5c8 : 0xe4c49a);
  const root = new THREE.Group(); scene.add(root);
  const body = new THREE.Mesh(new THREE.SphereGeometry(0.8, 10, 8), fur); body.scale.set(1.25, 0.82, 0.72); body.position.set(0, 1.05, 0); root.add(body);
  for (const x of [-0.52, 0.52]) for (const z of [-0.25,0.25]) addSegment(root,new THREE.Vector3(x,0.95,z),new THREE.Vector3(x*1.06,0.12,z),0.14,fur);
  const head = new THREE.Group(); head.position.set(0.72,1.68,0.04); root.add(head);
  const skull = new THREE.Mesh(new THREE.SphereGeometry(elephant?0.54:0.42,10,8),fur); skull.scale.set(1.05,1,0.9); head.add(skull);
  if (elephant) {
    for (const x of [-0.45,0.45]) { const ear=new THREE.Mesh(new THREE.SphereGeometry(0.3,8,6),light); ear.scale.set(0.55,1.25,0.24); ear.position.set(x,0.02,0); head.add(ear); }
    const trunk=new THREE.Mesh(new THREE.CapsuleGeometry(0.13,0.5,3,7),light); trunk.position.set(0,-0.42,0.35); trunk.rotation.x=-0.25; head.add(trunk);
  } else {
    for (const x of [-0.28,0.28]) { const ear=new THREE.Mesh(new THREE.ConeGeometry(0.15,0.36,5),light); ear.position.set(x,0.34,0); head.add(ear); }
    const muzzle=new THREE.Mesh(new THREE.SphereGeometry(0.2,8,6),light); muzzle.position.set(0,-0.16,0.34); head.add(muzzle);
    if (lion) { const mane=new THREE.Mesh(new THREE.SphereGeometry(0.58,9,7),makeMaterial(0x704329)); mane.position.z=-0.08; head.add(mane); skull.position.z=0.12; }
    if (tiger) for (const x of [-0.24,-0.08,0.08,0.24]) { const stripe=new THREE.Mesh(new THREE.BoxGeometry(0.05,0.58,0.03),makeMaterial(0x251d1b)); stripe.position.set(x,0,0.37); head.add(stripe); }
  }
  for (const x of [-0.15,0.15]) { const eye=new THREE.Mesh(new THREE.SphereGeometry(0.04,6,5),new THREE.MeshBasicMaterial({color:0x171717})); eye.position.set(x,0.06,0.37); head.add(eye); }
  const auraColor = lower.includes("blue aura") ? 0x72baff : 0xffc56c;
  const aura = new THREE.Mesh(new THREE.TorusGeometry(0.98,0.025,5,40),new THREE.MeshBasicMaterial({color:auraColor,transparent:true,opacity:0.45})); aura.position.set(0,1.6,-0.5); root.add(aura);
  const gada = new THREE.Group(); root.add(gada);
  return { root, head, gada, aura, auraOuter: aura };
}

function createSimpleHero(scene: THREE.Scene, prompt: string) {
  const lower = prompt.toLowerCase();
  const robot = has(lower,["robot","android","cyborg","mecha"]);
  const skinColor = lower.includes("blue skin") ? 0x4d87c6 : 0xc98555;
  const outfitColor = lower.includes("red outfit") ? 0x9c2637 : lower.includes("green outfit") ? 0x32734e : lower.includes("black suit") ? 0x242a3a : 0x426fa7;
  const root=new THREE.Group(); scene.add(root);
  const skin=makeMaterial(robot?0x8cbac7:skinColor); const outfit=makeMaterial(robot?0x3d788f:outfitColor,0.58,robot?0.35:0.02);
  const torso=new THREE.Mesh(new THREE.CapsuleGeometry(0.46,0.75,4,8),outfit); torso.position.y=1.35; root.add(torso);
  const head=new THREE.Group(); head.position.set(0,2.23,0.04); root.add(head);
  const skull=new THREE.Mesh(robot?new THREE.BoxGeometry(0.78,0.72,0.62):new THREE.SphereGeometry(0.43,10,8),skin); head.add(skull);
  for(const x of [-0.16,0.16]) { const eye=new THREE.Mesh(new THREE.SphereGeometry(0.048,6,5),new THREE.MeshBasicMaterial({color:robot?0x69e5ff:0xfff4dc})); eye.position.set(x,0.04,0.34); head.add(eye); }
  const limb=makeMaterial(robot?0x5a93a5:skinColor);
  addSegment(root,new THREE.Vector3(-0.38,1.7,0),new THREE.Vector3(-0.76,1.12,0.04),0.13,limb);
  addSegment(root,new THREE.Vector3(0.38,1.7,0),new THREE.Vector3(0.76,1.18,0.04),0.13,limb);
  for(const x of [-0.23,0.23]) addSegment(root,new THREE.Vector3(x,0.62,0),new THREE.Vector3(x*1.18,0.12,0.04),0.14,limb);
  const aura = new THREE.Mesh(new THREE.TorusGeometry(1.0,0.025,5,40),new THREE.MeshBasicMaterial({color:0xffc56c,transparent:true,opacity:0.42})); aura.position.set(0,1.75,-0.48); root.add(aura);
  const gada=new THREE.Group(); root.add(gada);
  return {root,head,gada,aura,auraOuter:aura};
}

function createScene(scene: THREE.Scene, prompt: string, referenceImageUrl: string | undefined, viewportWidth: number, viewportHeight: number) {
  const lower = prompt.toLowerCase();
  const hanumanRequested = has(lower,["hanuman","bajrang","bajrangbali","anjaneya","hanuman ji","हनुमान","बजरंगबली"]);
  const animalRequested = has(lower,["lion","tiger","elephant","dog","cat","puppy","kitten","hathi","bagh","sher","billi","kutta"]);
  const forest = has(lower,["forest","jungle","rainforest","woods","jangal"]);
  const ocean = has(lower,["ocean","sea","beach","underwater","waterfall","samundar","sagar","nadi","river","lake"]);
  const city = has(lower,["city","cityscape","urban","cyberpunk","street","shehar","shahar","market"]);
  const desert = has(lower,["desert","sand dunes","sahara","registan"]);
  const space = has(lower,["space","galaxy","cosmic","nebula","universe"]);
  const snow = has(lower,["snow","snowfall","ice","winter","barf"]);
  const mountain = has(lower,["mountain","himalaya","himalayan","cliff","peak","pahad","parvat"]);
  const night = has(lower,["night","midnight","moonlight","dark","raat","chandni"]);
  const sunset = has(lower,["sunset","dusk","evening","golden hour","shaam","sham","suraj dhal"]);
  const noTemple = has(lower,["no temple","without temple","no mandir","without mandir"]);
  const temple = !noTemple && (has(lower,["temple","mandir","devotional","ashram"]) || (hanumanRequested && !forest && !ocean && !city && !desert && !space && !snow && !mountain));
  let palette = space ? {sky:0x080d28,fog:0x11183f,ground:0x1d214b,key:0x8da8ff,fill:0x6f5cff,particle:0xa9bfff} :
    forest ? {sky:0x102d2b,fog:0x1d453c,ground:0x244735,key:0x9dcf83,fill:0x3e8a65,particle:0x9fe5a4} :
    ocean ? {sky:0x0d4266,fog:0x216b85,ground:0x176e80,key:0xa5ecf4,fill:0x397fca,particle:0x91ecf2} :
    city ? {sky:0x11152c,fog:0x25284b,ground:0x252b42,key:0xff9b65,fill:0x6574ce,particle:0xff83cb} :
    desert ? {sky:0x7d4b50,fog:0xc47a58,ground:0xb98558,key:0xffd091,fill:0xc36f50,particle:0xffd8a1} :
    snow ? {sky:0x385e80,fog:0xa9cadc,ground:0x9db7c8,key:0xf0f7ff,fill:0x91bbd6,particle:0xf6fbff} :
    night ? {sky:0x0a1029,fog:0x202747,ground:0x20273e,key:0xb3c9ff,fill:0x6574bf,particle:0xdbe7ff} :
    sunset ? {sky:0x5b2c51,fog:0xb56b66,ground:0x5a3c4d,key:0xffc17b,fill:0xf18268,particle:0xffd49a} :
    mountain ? {sky:0x304e77,fog:0x9baeb9,ground:0x46596b,key:0xe7f0f7,fill:0x8aa5bb,particle:0xf5fbff} :
    {sky:0x17172d,fog:0x352b3f,ground:0x433042,key:0xffd49a,fill:0x637dff,particle:0xffcf77};

  if (night) palette = {...palette, sky:0x080f2b, fog:0x192647, ground:0x17233d, key:0xaac8ff, fill:0x557de0, particle:0xd8e6ff};
  else if (sunset) palette = {...palette, sky:0x632d56, fog:0xb56b67, ground:0x553e50, key:0xffc17b, fill:0xf1856a, particle:0xffd9a4};
  else if (has(lower,["sunrise","dawn","subah","morning"])) palette = {...palette, sky:0x496d9c, fog:0xc69a8c, key:0xffddb5, fill:0xffa96c};
  if (has(lower,["blue aura","blue lighting","neela prakash"])) palette = {...palette, fill:0x4e9cff, particle:0x9bd1ff};
  if (has(lower,["purple aura","purple lighting"])) palette = {...palette, fill:0xa57bff, particle:0xd0b5ff};

  scene.background=new THREE.Color(palette.sky);
  scene.fog=new THREE.Fog(palette.fog,11,30);
  const ground=new THREE.Mesh(new THREE.PlaneGeometry(60,60),makeMaterial(palette.ground)); ground.rotation.x=-Math.PI/2; ground.position.y=-0.08; scene.add(ground);

  // Environment geometry is selected from the actual prompt instead of always drawing a temple.
  if (temple) {
    const stone=makeMaterial(0x704b4b); const gold=makeMaterial(0xd28e53,0.45,0.3);
    for(const x of [-2.45,2.45]) { const pillar=new THREE.Mesh(new THREE.BoxGeometry(0.42,2.8,0.46),stone); pillar.position.set(x,1.35,-3); scene.add(pillar); const spire=new THREE.Mesh(new THREE.ConeGeometry(0.58,1.1,6),gold); spire.position.set(x,3.28,-3); scene.add(spire); }
    const lintel=new THREE.Mesh(new THREE.BoxGeometry(5.2,0.35,0.5),gold); lintel.position.set(0,2.8,-3); scene.add(lintel);
    const centerSpire=new THREE.Mesh(new THREE.ConeGeometry(0.95,1.25,7),gold); centerSpire.position.set(0,3.55,-3); scene.add(centerSpire);
  } else if (forest) {
    for(let i=0;i<10;i++){ const x=-7+i*1.55; const trunk=new THREE.Mesh(new THREE.CylinderGeometry(0.12,0.2,3.8,6),makeMaterial(0x55402d)); trunk.position.set(x,1.8,-4-(i%3)); scene.add(trunk); const crown=new THREE.Mesh(new THREE.ConeGeometry(1.05,2.5,7),makeMaterial(i%2?0x28583e:0x326b45)); crown.position.set(x,4,-4-(i%3)); scene.add(crown); }
  } else if (ocean) {
    const water=new THREE.Mesh(new THREE.PlaneGeometry(50,12),new THREE.MeshStandardMaterial({color:0x1b82a0,roughness:0.26,metalness:0.28,transparent:true,opacity:0.85})); water.rotation.x=-Math.PI/2; water.position.set(0,0.02,-2); scene.add(water);
  } else if (city) {
    for(let i=0;i<10;i++){ const x=-7+i*1.55; const h=2.4+(i%4)*0.75; const building=new THREE.Mesh(new THREE.BoxGeometry(1.1,h,0.9),makeMaterial(0x242b48,0.5,0.3)); building.position.set(x,h/2,-5-(i%2)); scene.add(building); for(let y=0;y<Math.floor(h/0.45);y++) for(let side=-1;side<=1;side+=2){ const win=new THREE.Mesh(new THREE.PlaneGeometry(0.12,0.17),new THREE.MeshBasicMaterial({color:0xffc977})); win.position.set(x+side*0.2,0.35+y*0.42,-4.52-(i%2)); scene.add(win); } }
  } else if (desert) {
    for(let i=0;i<4;i++){ const dune=new THREE.Mesh(new THREE.SphereGeometry(2.8,10,6),makeMaterial(i%2?0xc58b59:0xb97a4e)); dune.scale.set(1,0.28,0.55); dune.position.set(-5+i*3.2,0.15,-5-i%2); scene.add(dune); }
  } else if (snow || mountain) {
    for(let i=0;i<7;i++){ const peak=new THREE.Mesh(new THREE.ConeGeometry(1.6+(i%3)*0.3,3.6+(i%2),5),makeMaterial(0x71899d)); peak.position.set(-8+i*2.45,1.2,-6-(i%2)); scene.add(peak); const cap=new THREE.Mesh(new THREE.ConeGeometry(0.65,1.35,5),makeMaterial(0xeaf3f8)); cap.position.set(-8+i*2.45,2.7+(i%2)*0.4,-6-(i%2)); scene.add(cap); }
  }
  if (space) {
    for(let i=0;i<90;i++){const star=new THREE.Mesh(new THREE.SphereGeometry(0.018+(i%3)*0.008,5,4),new THREE.MeshBasicMaterial({color:0xe4eaff})); star.position.set(((i*47)%17)-8,((i*29)%9)+0.5,-8-(i%4)); scene.add(star);}
    const planet=new THREE.Mesh(new THREE.SphereGeometry(1.05,12,9),makeMaterial(0x705ea9,0.8,0.05)); planet.position.set(4,3.5,-8); scene.add(planet);
  }
  // Prompt-selected VFX props; each is built from geometry at render time (not a stored image).
  if (has(lower,["fire", "flames", "aag", "agni", "embers"])) {
    for (let i=0;i<7;i++) {
      const flame = new THREE.Mesh(new THREE.ConeGeometry(0.18 + (i%3)*0.05, 0.75 + (i%2)*0.35, 6),
        new THREE.MeshBasicMaterial({ color: i%2 ? 0xff8b32 : 0xffd36a, transparent:true, opacity:0.8 }));
      flame.position.set(-2.8 + i*0.9, 0.38, -0.1 - (i%2)*0.45); scene.add(flame);
    }
  }
  if (has(lower,["lightning", "electric", "bijli"])) {
    for (const x of [-2.7, 2.8]) {
      const points = [new THREE.Vector3(x,5.4,-2), new THREE.Vector3(x-0.35,4.4,-2), new THREE.Vector3(x+0.18,3.65,-2), new THREE.Vector3(x-0.22,2.75,-1.8)];
      const bolt = new THREE.Mesh(new THREE.TubeGeometry(new THREE.CatmullRomCurve3(points), 12, 0.025, 4, false),
        new THREE.MeshBasicMaterial({ color:0x9bd8ff })); scene.add(bolt);
    }
  }
  if (has(lower,["smoke", "mist", "fog effect", "dhua" ])) {
    for (let i=0;i<6;i++) {
      const puff = new THREE.Mesh(new THREE.SphereGeometry(0.55+(i%2)*0.18,7,5), new THREE.MeshBasicMaterial({ color:0xb9c1cf, transparent:true, opacity:0.10, depthWrite:false }));
      puff.position.set(-3.2+i*1.25,0.5+(i%3)*0.22,-0.6); puff.scale.y=0.55; scene.add(puff);
    }
  }
  if (!forest && !ocean && !city && !desert && !space && !snow && !mountain && !temple) {
    const sun=new THREE.Mesh(new THREE.SphereGeometry(0.68,12,8),new THREE.MeshBasicMaterial({color:palette.key})); sun.position.set(0,4.2,-7); scene.add(sun);
  }

  const hero=hanumanRequested?createHanuman(scene,prompt):animalRequested?createAnimalHero(scene,prompt):createSimpleHero(scene,prompt);
  hero.root.position.x=referenceImageUrl?-0.75:0;
  const closeUp=has(lower,["close up","close-up","portrait shot"]);
  const wide=has(lower,["wide shot","wide angle","establishing shot"]);
  const camera=new THREE.PerspectiveCamera(38,viewportWidth/viewportHeight,0.1,80);
  const lowAngle=has(lower,["low angle","low-angle","hero angle"]);
  const highAngle=has(lower,["high angle","high-angle","top down","top-down"]);
  camera.position.set(0,lowAngle?1.25:highAngle?5.1:closeUp?2.9:2.65,closeUp?7.2:wide?12.2:9.5);
  const cameraStartZ = camera.position.z;
  camera.lookAt(0,1.55,-0.2);

  // Show the exact uploaded source as a textured element in the 3D scene.
  let referencePanel: THREE.Mesh | null=null;
  const referenceTextureState: { current: THREE.Texture | null } = { current: null };
  if(referenceImageUrl){
    const frame=new THREE.Mesh(new THREE.BoxGeometry(1.95,1.42,0.12),makeMaterial(0xe0b45e,0.34,0.45)); frame.position.set(2.15,1.75,0.08); scene.add(frame);
    const plane=new THREE.Mesh(new THREE.PlaneGeometry(1.78,1.25),new THREE.MeshBasicMaterial({color:0x303030,side:THREE.DoubleSide})); plane.position.set(2.15,1.75,0.15); scene.add(plane); referencePanel=plane;
    new THREE.TextureLoader().load(referenceImageUrl,(texture)=>{ texture.colorSpace=THREE.SRGBColorSpace; texture.anisotropy=1; referenceTextureState.current=texture; const material=plane.material as THREE.MeshBasicMaterial; material.map=texture; material.color.set(0xffffff); material.needsUpdate=true; },undefined,()=>{ console.warn("Reference image could not be loaded into the 3D scene."); });
  }

  const ambient=new THREE.HemisphereLight(palette.key,palette.ground,1.45); scene.add(ambient);
  const keyLight=new THREE.DirectionalLight(palette.key,2.2); keyLight.position.set(-3.8,7,5); scene.add(keyLight);
  const rim=new THREE.PointLight(palette.fill,13,12,2); rim.position.set(2.4,3.2,-1.2); scene.add(rim);
  if(has(lower,["cinematic","film look","movie look","light beam","light beams","god rays","volumetric","vfx","cinematic lighting"])){
    const beamMaterial=new THREE.MeshBasicMaterial({color:palette.key,transparent:true,opacity:0.06,depthWrite:false,side:THREE.DoubleSide});
    for(const x of [-1.6,1.6]){const beam=new THREE.Mesh(new THREE.ConeGeometry(0.52,6,9,1,true),beamMaterial);beam.position.set(x,3,-1.8);beam.rotation.z=x<0?0.18:-0.18;scene.add(beam);}
  }
  const showParticles=!has(lower,["no particles","without particles","particles mat","bina particles"]);
  const particleCount=showParticles?(has(lower,["many particles","heavy particles","dense particles"])?90:45):0;
  const positions=new Float32Array(particleCount*3); const speeds=new Float32Array(particleCount);
  for(let i=0;i<particleCount;i++){positions[i*3]=(Math.random()-.5)*8;positions[i*3+1]=Math.random()*5;positions[i*3+2]=(Math.random()-.5)*4-1.5;speeds[i]=0.12+Math.random()*0.3;}
  const geometry=new THREE.BufferGeometry(); geometry.setAttribute("position",new THREE.BufferAttribute(positions,3));
  const particleColor=has(lower,["petal","flower","phool"])?0xff9dc5:has(lower,["snow","snowfall","barf"])?0xf1f8ff:has(lower,["blue lightning","electric","lightning","bijli"])?0x85c7ff:has(lower,["fire","ember","aag"])?0xff893d:palette.particle;
  const material=new THREE.PointsMaterial({color:particleColor,size:has(lower,["large particles"])?0.11:0.065,transparent:true,opacity:0.88,blending:THREE.AdditiveBlending,depthWrite:false});
  const particles=new THREE.Points(geometry,material); scene.add(particles);
  const turn=has(lower,["orbit camera","orbit around","orbiting camera"]);
  const panLeft=has(lower,["pan left","camera left"]); const panRight=has(lower,["pan right","camera right"]);
  const flying=has(lower,["fly","flying","levitate","floating in air"]);
  const raining=has(lower,["rain","rainfall","barish"]);
  const zoomIn=has(lower,["zoom in","push in","dolly in"]);
  const zoomOut=has(lower,["zoom out","pull back","dolly out"]);
  return {hero,camera,cameraStartZ,ambient,keyLight,rim,particles,geometry,speeds,particleCount,referencePanel,referenceTextureState,turn,panLeft,panRight,flying,raining,zoomIn,zoomOut};
}

export default function ThreeDVFXStudio({ prompt, referenceImageUrl, onSaved, durationSeconds = 5, fps = 8, aspectRatio = "16:9", quality = "sd" }: Props) {
  const canvasRef = useRef<HTMLCanvasElement | null>(null);
  const rendererRef = useRef<THREE.WebGLRenderer | null>(null);
  const [phase,setPhase]=useState<Phase>("loading");
  const [message,setMessage]=useState("Building your prompt-directed low-poly 3D scene…");
  const [videoUrl,setVideoUrl]=useState("");
  const [webglInfo,setWebglInfo]=useState("Checking browser graphics support");
  useEffect(()=>{
    const canvas=canvasRef.current; if(!canvas)return;
    let renderer:THREE.WebGLRenderer; let cleanupScene:(()=>void)|undefined;
    try{
      const gl=canvas.getContext("webgl2",{powerPreference:"low-power",antialias:false});
      if(!gl)throw new Error("WebGL 2 is unavailable. Enable hardware acceleration or update the Intel HD 530 driver.");
      renderer=new THREE.WebGLRenderer({canvas,context:gl,antialias:false,alpha:false,powerPreference:"low-power"});
      const ratioParts = aspectRatio.split(":").map(Number); const ratioW = ratioParts[0] || 16; const ratioH = ratioParts[1] || 9;
      const longEdge = quality === "full-hd" ? 1920 : quality === "hd" || quality === "hdr-style" ? 1280 : 854;
      const renderWidth = ratioW >= ratioH ? longEdge : Math.round(longEdge * ratioW / ratioH);
      const renderHeight = ratioH > ratioW ? longEdge : Math.round(longEdge * ratioH / ratioW);
      renderer.setPixelRatio(1); renderer.setSize(renderWidth,renderHeight,false); renderer.outputColorSpace=THREE.SRGBColorSpace; renderer.toneMapping=THREE.ACESFilmicToneMapping; renderer.toneMappingExposure=1.12; renderer.shadowMap.enabled=false;
      rendererRef.current=renderer;
      const scene=new THREE.Scene();
      const built=createScene(scene,prompt,referenceImageUrl,renderWidth,renderHeight);
      const start=performance.now();
      renderer.setAnimationLoop(()=>{
        const time=(performance.now()-start)/1000;
        built.hero.root.position.y=(built.flying?0.36:0.035)+Math.sin(time*(built.flying?1.6:1.8))*(built.flying?0.16:0.04);
        if(has(prompt.toLowerCase(),["turn","turning","look around"])) built.hero.root.rotation.y=Math.sin(time*0.7)*0.32;
        else built.hero.root.rotation.y=Math.sin(time*0.42)*0.07;
        built.hero.head.rotation.y=Math.sin(time*0.72)*0.035;
        if(built.hero.gada.visible) built.hero.gada.rotation.z=-0.16+Math.sin(time*1.4)*0.035;
        built.hero.aura.rotation.z=time*0.22;
        if (built.hero.auraOuter !== built.hero.aura) built.hero.auraOuter.rotation.z=-time*0.13;
        built.rim.intensity=13+Math.sin(time*2.1)*2;
        if(built.turn){built.camera.position.x=Math.sin(time*0.42)*2.2;built.camera.position.z=built.cameraStartZ+Math.cos(time*0.42)*0.55;}
        else if(built.panLeft)built.camera.position.x=-0.65-Math.sin(time*0.18)*0.25;
        else if(built.panRight)built.camera.position.x=0.65+Math.sin(time*0.18)*0.25;
        else built.camera.position.x=Math.sin(time*0.18)*0.16;
        if (!built.turn && built.zoomIn) built.camera.position.z=built.cameraStartZ-0.45-0.18*Math.sin(time*0.8);
        else if (!built.turn && built.zoomOut) built.camera.position.z=built.cameraStartZ+0.55+0.16*Math.sin(time*0.7);
        else if (!built.turn) built.camera.position.z=built.cameraStartZ;
        built.camera.lookAt(referenceImageUrl?-0.15:0,1.55,-0.2);
        const attr=built.geometry.getAttribute("position") as THREE.BufferAttribute; const arr=attr.array as Float32Array;
        for(let i=0;i<built.particleCount;i++){const y=i*3+1;arr[y]+=built.speeds[i]*0.012*(built.raining?-2:1);arr[i*3]+=Math.sin(time*0.7+i)*0.0008;if(built.raining?arr[y]<0.05:arr[y]>5.2){arr[y]=built.raining?5.1:0.12;arr[i*3]=(Math.random()-.5)*8;}}
        attr.needsUpdate=true; renderer.render(scene,built.camera);
      });
      cleanupScene=()=>{renderer.setAnimationLoop(null);scene.traverse((obj)=>{const mesh=obj as THREE.Mesh;mesh.geometry?.dispose?.();const mat=mesh.material;if(Array.isArray(mat))mat.forEach(m=>{const map=(m as THREE.MeshStandardMaterial).map;map?.dispose();m.dispose();});else if(mat){const map=(mat as THREE.MeshStandardMaterial).map;map?.dispose();mat.dispose();}});built.referenceTextureState.current?.dispose();renderer.dispose();rendererRef.current=null;};
      setWebglInfo(`WebGL 2 ready · ${renderWidth}×${renderHeight} · ${fps} FPS export target · ${renderer.capabilities.maxTextureSize}px texture limit`);
      setPhase("ready");setMessage(referenceImageUrl?"Your uploaded reference is loaded into the 3D preview as a visible textured plane. Prompt keywords also change the 3D subject preset, environment, light, camera and VFX. CPU mode cannot turn a flat photo into a rigged 3D character.":"Scene assembled from prompt-recognized presets: subject, environment, colors, camera and VFX. This is procedural low-poly 3D, not neural text-to-3D.");
    }catch(error){setPhase("error");setMessage(error instanceof Error?error.message:"Could not initialize WebGL 2.");setWebglInfo("3D preview unavailable on this browser/device");}
    return ()=>{cleanupScene?.();};
  },[prompt,referenceImageUrl,aspectRatio,quality,fps]);

  const renderVideo=useCallback(async()=>{
    const renderer=rendererRef.current;const canvas=canvasRef.current;if(!renderer||!canvas)return;
    if(!("MediaRecorder" in window)||!canvas.captureStream){setPhase("error");setMessage("This browser cannot export canvas video. Try current Chrome or Edge.");return;}
    const safeDuration = Math.max(1, Math.min(60, Math.floor(durationSeconds)));
    const safeFps = Math.max(5, Math.min(24, Math.floor(fps)));
    setPhase("recording");setMessage(`Recording a ${safeDuration}-second prompt-directed 3D VFX animation in your browser… Keep this tab open.`);
    try{
      const stream=canvas.captureStream(safeFps);const mime=MediaRecorder.isTypeSupported("video/webm;codecs=vp8")?"video/webm;codecs=vp8":"video/webm";
      const recorder=new MediaRecorder(stream,{mimeType:mime,videoBitsPerSecond:500000});const chunks:BlobPart[]=[];
      recorder.ondataavailable=e=>{if(e.data.size)chunks.push(e.data);};
      recorder.onerror=()=>{stream.getTracks().forEach(t=>t.stop());setPhase("error");setMessage("Browser video recording failed. Check WebGL and MediaRecorder support.");};
      recorder.onstop=async()=>{
        stream.getTracks().forEach(t=>t.stop());const blob=new Blob(chunks,{type:"video/webm"});if(!blob.size){setPhase("error");setMessage("No video frames were captured.");return;}
        const url=URL.createObjectURL(blob);setVideoUrl(old=>{if(old)URL.revokeObjectURL(old);return url;});setPhase("saving");setMessage("Video rendered. Saving to this conversation…");
        try{const form=new FormData();form.append("file",blob,`prompt-directed-3d-vfx-${safeDuration}s.webm`);const response=await fetch("/api/backend/uploads",{method:"POST",body:form});const data=await response.json().catch(()=>({}));if(!response.ok||!data.id)throw new Error(data.detail||`Upload failed (${response.status})`);await onSaved(data.id as string);setPhase("ready");setMessage("3D VFX video saved in this conversation. Preview and download are available.");}
        catch(err){setPhase("error");setMessage(err instanceof Error?`Video rendered but could not be saved: ${err.message}`:"Video rendered but could not be saved.");}
      };
      recorder.start(250);window.setTimeout(()=>{if(recorder.state==="recording")recorder.stop();},safeDuration*1000);
    }catch(err){setPhase("error");setMessage(err instanceof Error?err.message:"Video rendering failed.");}
  },[onSaved,durationSeconds,fps]);
  useEffect(()=>()=>{if(videoUrl)URL.revokeObjectURL(videoUrl);},[videoUrl]);
  return <section className="threeStudio">
    <div className="threeStudioTop"><div><b>3D + VFX Studio</b><small>Prompt-directed procedural 3D · browser render · no GPU server</small></div><span className={`threeState ${phase}`}>{phase==="ready"?"READY":phase.toUpperCase()}</span></div>
    <div className="threeCanvasWrap"><canvas ref={canvasRef} className="threeCanvas" style={{aspectRatio: aspectRatio.replace(":", " / ")}} aria-label="Prompt-directed 3D preview"/><div className="threeVfxBadge">✦ PROMPT SCENE · CAMERA · VFX</div></div>
    {referenceImageUrl&&<div className="threeReferenceBlock"><b>Uploaded reference image</b><img src={referenceImageUrl} alt="Your uploaded reference used in the 3D scene"/><small>The exact uploaded image is shown in the scene reference panel. CPU rendering does not reconstruct a new 3D mesh from the photo.</small></div>}
    <p className={phase==="error"?"threeError":"threeMessage"}>{message}</p>
    {videoUrl&&<video className="videoPreview" controls playsInline preload="metadata"><source src={videoUrl} type="video/webm"/></video>}
    <div className="threeStudioActions"><button type="button" onClick={()=>void renderVideo()} disabled={phase!=="ready"}>{phase==="recording"?"Rendering…":phase==="saving"?"Saving…":`Render ${durationSeconds}-sec video`}</button>{videoUrl&&<a href={videoUrl} download="prompt-directed-3d-vfx.webm">Download WEBM</a>}</div>
    <small className="threeDeviceNote">{webglInfo}. Browser export is WebM. Long/FHD renders can be very slow on Intel HD 530; HDR-style is an SDR grade. Request: {prompt.slice(0,220)}</small>
  </section>;
}
