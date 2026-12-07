#!/usr/bin/env python3
# Deterministic own-source PCB surface textures; metadata-only ranges, no geometry/network/runtime writes.
import argparse,copy,gzip,hashlib,io,json,math,struct,subprocess
from pathlib import Path
from PIL import Image
import PIL

def H(b):return hashlib.sha256(b).hexdigest()
def J(d):return (json.dumps(d,ensure_ascii=False,indent=2)+'\n').encode()
def main(lane,reference,out,state):
    old=lane/'docs/platform/evidence/ports-waveshare-20261201/followups/p4module35057-cpu-candidate-round20c-20261205';asset=old/'payload/web/platform/assets/waveshare-p4-module-16mb-ipex-cpu-draft'
    mb=(asset/'model.json').read_bytes();model=json.loads(mb);packed=(asset/'geometry.bin.gz').read_bytes();assert H(mb)=='f3ebcde3f8a2c1ceca7cb22ba527ce4fa29344254128933f2e97246557528f62' and H(packed)=='1981275029e01fe31cf0d3eaf6377441ac068d7227075c0c2c2f5ff8fec2ae6d';raw=gzip.decompress(packed)
    catalogPath=reference/'web/platform/catalog/products.json';catalogBytes=catalogPath.read_bytes();product=next(r for r in json.loads(catalogBytes)['items'] if r['id']=='waveshare-esp32-p4-module-16mb-ipex');assert product['sku']=='35057' and product['interfaces']==[]
    formalPath=reference/'web/platform/assets/waveshare-p4-module-mechanical/model.json';assert H(formalPath.read_bytes())=='722d82939401614eda958e833d90142c6ed488b4458be57fc6a6e28458142b12'
    baseline={'formalInspectedRef':'9bfed30348b06daf3aa2806cbad1becd0300f66a','formalHeadObservedAtGeneration':subprocess.check_output(['git','-C',str(reference),'rev-parse','HEAD'],text=True).strip(),'formalTarget':product,'formalTargetLeafSha256':H(json.dumps(product,ensure_ascii=False,separators=(',',':')).encode()),'formalCatalogSha256':H(catalogBytes),'formalModelSha256':H(formalPath.read_bytes()),'laneBefore':'d28c300da15a8dfedb98fc6d3a73074b76c29c23','priorCandidateModelSha256':H(mb),'geometryOwner':{'path':str((asset/'geometry.bin.gz').relative_to(lane)),'bytes':len(packed),'sha256':H(packed),'copyCreated':False},'formalAndMaterialsReadOnly':True}
    specs=[{'side':'front','phase':'p4module35057-source-round20-20261205','sourceId':'own-sku35057-front','expectedHash':'dbc21c4f9ed1ceacab09adebf6ea7c0a84db803dc0ef85e6dde3ef1da2c7f29b','box':[366,197,1214,1029],'size':768,'rimBandMm':.85,'excludedSourceBoxes':[]}, {'side':'back','phase':'p4module35057-native-source-round20b-20261205','sourceId':'own-sku35057-back-normal','expectedHash':'a71f4e62f13096b2f075a9cd95e487564feada83cdab929882b6331b371d030e','box':[434,252,1153,966],'size':720,'rimBandMm':None,'excludedSourceBoxes':[[460,274,552,312],[1033,907,1128,946]]}]
    payload={};records=[];images={};contactData=json.loads((old/'source-recheck.json').read_text())['contactRows']
    for spec in specs:
        receipts=json.loads((old.parent/spec['phase']/'source-receipts.json').read_text());receipt=next(r for r in receipts['records'] if r['id']==spec['sourceId']);source=lane/receipt['file'];sourceBytes=source.read_bytes();assert H(sourceBytes)==spec['expectedHash']==receipt['sha256'];original=Image.open(io.BytesIO(sourceBytes)).convert('RGB');x0,y0,x1,y1=spec['box'];n=spec['size'];coef=[(x1-x0)/(n-1),0,x0,0,(y1-y0)/(n-1),y0,0,0];warped=original.transform((n,n),Image.Transform.PERSPECTIVE,coef,Image.Resampling.BICUBIC);rgba=warped.convert('RGBA');pixels=rgba.load();kept=0;removedRaised=0;removedUncertain=0
        for y in range(n):
            for x in range(n):
                r,g,b=warped.getpixel((x,y));keep=True
                if spec['rimBandMm'] is not None and min(x,y,n-1-x,n-1-y)*25/(n-1)>spec['rimBandMm']:keep=False;removedRaised+=1
                sx=x0+x*(x1-x0)/(n-1);sy=y0+y*(y1-y0)/(n-1)
                if any(a<=sx<=c and bb<=sy<=d for a,bb,c,d in spec['excludedSourceBoxes']):keep=False;removedUncertain+=1
                if min(r,g,b)>235:keep=False
                pixels[x,y]=(r,g,b,255) if keep else (0,0,0,0);kept+=int(keep)
        output=io.BytesIO();rgba.save(output,format='PNG',optimize=True,compress_level=9);data=output.getvalue();name='pcb-'+spec['side']+'-surface.png';payload[name]=data;images[spec['side']]=rgba
        # Appearance correspondence is measured tangentially along each known contact; not mating or pin electrical proof.
        observations=[]
        for row in contactData:
            px,py=row['nativeArcCenterMm'];u=(px+12.5)/25;u=1-u if spec['side']=='back' else u;v=(12.5-py)/25;cx=u*(n-1);cy=v*(n-1);bank=row['side'];window=[];rad=.42*(n-1)/25;depth=.75*(n-1)/25
            for yy in range(max(0,int(cy-rad-depth)),min(n,int(cy+rad+depth)+1)):
                for xx in range(max(0,int(cx-rad-depth)),min(n,int(cx+rad+depth)+1)):
                    tangent=yy-cy if bank in ['left','right'] else xx-cx;normal=xx-cx if bank in ['left','right'] else yy-cy
                    if abs(tangent)>rad or abs(normal)>depth:continue
                    r,g,b,a=rgba.getpixel((xx,yy))
                    if a and r>90 and g>70 and r>1.06*g and b<.92*g:window.append((xx,yy))
            assert window,('Missing visible contactgold',spec['side'],row['pin'])
            tangential=sum((y-cy if bank in ['left','right'] else x-cx) for x,y in window)/len(window)*25/(n-1)
            observations.append({'pin':row['pin'],'goldPixelCount':len(window),'tangentialPhotoResidualMm':tangential})
        maximum=max(abs(r['tangentialPhotoResidualMm']) for r in observations);assert maximum<=.35
        records.append({'side':spec['side'],'originalReceipt':receipt,'sourceImagePixels':list(original.size),'sourcePcbBoundaryBoxPixels':spec['box'],'boundaryPickUncertaintyPixels':3,'outputPixels':[n,n],'outputToSourceHomography':coef+[1],'sourceBoundsMm':[-12.5,-12.5,12.5,12.5],'backURendererMirror':spec['side']=='back','resampling':'PillowBICUBIC','frontOuterBandOnlyMm':spec['rimBandMm'],'excludedUnknownRearSourceBoxesPixels':spec['excludedSourceBoxes'],'whiteBackgroundAlphaCut':'allchannels>235','opaquePixels':kept,'raisedInteriorMaskedPixels':removedRaised,'unknownRearMaskedPixels':removedUncertain,'texture':name,'textureBytes':len(data),'textureSha256':H(data),'contactAppearanceRows':observations,'maximumTangentialPhotoResidualMm':maximum,'appearanceThresholdMm':.35,'appearanceThresholdMeaning':'Uncalibratedphoto correspondence only; chosen before texture generation, not manufacture/mating tolerance.','oldSourceUtcNotRefreshed':True,'opaqueRGBExactlyWarpedSource':True,'transparentRGBZeroedForSize':True,'manufacturerBackBodyReusedAcrossOptions':spec['side']=='back'})
    # Metadata-only split of exact existing float32 ranges; no re-encoding/copy of the source geometry.
    base=model['parts'][0];assert base['name']=='pcb-main' and base['vertexCount']==5724;runs=[]
    for i in range(base['vertexCount']//3):
        rows=list(struct.iter_unpack('<ffffff',raw[i*72:i*72+72]));nz=sum(v[5] for v in rows)/3;label='front' if nz>.999 else 'back' if nz<-.999 else 'edge'
        if runs and runs[-1]['kind']==label:runs[-1]['vertexCount']+=3
        else:runs.append({'kind':label,'byteOffset':i*72,'vertexCount':3})
    assert [r['kind'] for r in runs]==['edge','front','edge','back','edge'] and sum(r['vertexCount'] for r in runs)==base['vertexCount'];parts=[];edge=0
    for run in runs:
        part=copy.deepcopy(base);kind=run['kind'];values=list(struct.iter_unpack('<ffffff',raw[run['byteOffset']:run['byteOffset']+run['vertexCount']*24]));part.update({'byteOffset':run['byteOffset'],'vertexCount':run['vertexCount'],'boundsMm':[[min(v[k] for v in values) for k in range(3)],[max(v[k] for v in values) for k in range(3)]]})
        if kind=='edge':edge+=1;part['name']='pcb-main' if edge==1 else 'pcb-main-edge-'+str(edge)
        else:
            part['name']='pcb-main-'+kind+'-face';z=0 if kind=='front' else -.7999996;assert max(abs(v[2]-z) for v in values)<1e-6
            part['texture']={'file':'pcb-'+kind+'-surface.png','projection':'xy','side':kind,'mode':'decal','boundsMm':[-12.5,-12.5,12.5,12.5],'zPlanesMm':[z],'zToleranceMm':.00001,'minNormalZ':.999};part['basis']='ExistingnativePCB planar triangles only. Ownsourcephoto appearance withrecordedpixelboundary/alpha; not PCB-layout/electrical/material verification. Photo excluded from wall/hole/raised-component faces.'
        parts.append(part)
    model['parts']=parts+model['parts'][1:];model['id']='waveshare-p4-module-16mb-ipex-surface-r21';model['artifacts']={'geometry.bin.gz':H(packed),**{k:H(v) for k,v in payload.items()}};model['limitations']+=['R21 source-bound PCB planar appearance update only. Frontperimeter photo avoids shield/ANT; backphoto is exactUgallery-linked but manufacturer-reused, with2unknown rear silverfeatures masked. Physicalfinish,hiddenlayout,revision,mating/electrical andGPUacceptance remain unknown.','No nativegeometryortriangle changes. Geometry is reused by immutable d28owner; metadataonly splits exact existing ranges into41drawgroups. Surface textures cannot cover holes or platedwalls and do not add realcopperthickness.']
    model['limitations']=[text for text in model['limitations'] if not text.startswith('UNADOPTED SKU35057 CPUcandidate:')]
    model['limitations'].append('Visibleflat front-rim/back PCBappearance nowuses source-registered photos, with3pixelboundaryuncertainty. This doesnotmodel platedcopperthickness or certify finish,hiddennet/layout,hardware revision,mating orphysicalfit; unknownrear silverfeatures remain masked.')
    model['sourceCoverage']['manufacturer-cad.stp.gz']['scope']='Allnative triangles retainedonce by immutablegeometryowner. Sourcecomponent0 nowhas9disjointdrawranges:5substrate ranges plus4platedwallgroups; no geometry copy/reencoding ornewphysicaltriangles.'
    model['sourceSearch']['sku35057SurfaceSource']={'record':'docs/platform/evidence/ports-waveshare-20261201/followups/p4module35057-surface-frame-round21-20261207/surface-registration.json','method':'Ownofficialphoto2Dregistration onexistingnativePCBplanes only','hardwareOrMatingAcceptance':False}
    model['provenance']['previousCandidateGenerator']={'path':model['provenance']['generator'],'sha256':model['provenance']['generatorSha256']};model['provenance']['generator']='docs/platform/evidence/ports-waveshare-20261201/followups/p4module35057-surface-frame-round21-20261207/prepare-surface.py';model['provenance']['generatorSha256']=H(Path(__file__).read_bytes());model['photoRegistration']={'method':'fixed-sourcePCB-boundary homography and masked planar decal; no3Dscale/axis change','record':'docs/platform/evidence/ports-waveshare-20261201/followups/p4module35057-surface-frame-round21-20261207/surface-registration.json'}
    payload['model.json']=J(model);payload['SOURCE-RIGHTS.txt']=b'Waveshare photographs and CAD retain manufacturer rights. Source crops and textures do not grant a new license.\n';payload['geometry-owner.json']=J(baseline['geometryOwner'])
    proposed='web/platform/assets/waveshare-p4-module-16mb-ipex-surface-r21/';plan={'targetId':product['id'],'sku':'35057','unadopted':True,'formalBeforeLeafSha256':baseline['formalTargetLeafSha256'],'formalBeforeModelSha256':baseline['formalModelSha256'],'formalModelBefore':product['model'],'proposedModelAfter':{**product['model'],'url':'./assets/waveshare-p4-module-16mb-ipex-surface-r21/model.json'},'operations':[{'path':proposed+k,'before':'absent','afterSha256':H(v),'bytes':len(v),'payload':'payload/'+proposed+k} for k,v in payload.items()]+[{'path':proposed+'geometry.bin.gz','before':'absent','afterSha256':H(packed),'bytes':len(packed),'operation':'reuse-immutable-owner-no-retained-copy','owner':baseline['geometryOwner']}],'catalogWritten':False,'modelScope':'exact35057 only; shared35058 untouched'}
    out.mkdir(parents=True,exist_ok=True);target=out/'payload'/proposed;
    if target.exists():
        guard=state/'unfrozen-current-guard.json' if (state/'unfrozen-current-guard.json').exists() else state/'unfrozen-initial-encoding.json';initial=json.loads(guard.read_text());assert H((target/'model.json').read_bytes())==initial['candidateModelSha256'];assert {f.name for f in target.iterdir()}==set(payload)
    target.mkdir(parents=True,exist_ok=True)
    expected={'newPayloadBytes':sum(len(v) for v in payload.values()),'geometryBytesRetainedNew':0,'reusedGeometryBytes':len(packed),'maxPublicAuditAndPrivateBytes':262144,'smallArchiveUpperBytes':sum(len(v) for v in payload.values())+262144,'GitObjectsReserveBytes':sum(len(v) for v in payload.values())+262144,'oldCumulativeBytes':json.loads((state/'budget-before.json').read_text())['conservativeExistingBytes'],'oldCapBytes':204472320};expected['retainedUpperBytes']=expected['newPayloadBytes']+expected['maxPublicAuditAndPrivateBytes']+expected['smallArchiveUpperBytes'];expected['cumulativeUpperBytes']=expected['oldCumulativeBytes']+expected['retainedUpperBytes']+expected['GitObjectsReserveBytes'];assert expected['retainedUpperBytes']<=6291456 and expected['cumulativeUpperBytes']<=204472320;(state/'encoding-estimate.json').write_bytes(J(expected))
    for name,data in payload.items():(target/name).write_bytes(data)
    (out/'formal-and-owner-bindings.json').write_bytes(J(baseline));(out/'surface-registration.json').write_bytes(J({'PillowVersion':PIL.__version__,'networkBytes':0,'sourcesAndMappings':records,'noSourceBodyCopy':True,'meaning':'Photo-backed visibleflat PCBsurface appearance only. Not identityproof of hiddenrevision,manufacturingcoppergeometry or materialfinish.'}));(out/'candidate-change-plan.json').write_bytes(J(plan));(out/'triangle-range-audit.json').write_bytes(J({'beforeCandidateModelSha256':H(mb),'afterModelSha256':H(payload['model.json']),'geometryBeforeAfterSha256':H(packed),'rawBytes':len(raw),'sourceGeometryCopied':False,'geometryReencoded':False,'originalSubstrateRanges':runs,'allNativeBytesRetainedByReference':True,'partsBefore':37,'partsAfter':len(model['parts']),'newPhysicalTriangles':0,'texturePlaneVertexCounts':{'front':2490,'back':2490},'platedWallPartsUnchanged':True,'ANTMetadataUnchanged':True,'sourceTransformUnchanged':True}));print(json.dumps({'newPayloadBytes':expected['newPayloadBytes'],'retainedUpperBytes':expected['retainedUpperBytes'],'cumulativeUpperBytes':expected['cumulativeUpperBytes'],'textures':[(r['side'],r['textureBytes'],r['maximumTangentialPhotoResidualMm']) for r in records],'parts':len(model['parts']),'afterModelSha256':H(payload['model.json']),'geometryReused':H(packed)}))
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--lane-root',type=Path,required=True);p.add_argument('--reference-root',type=Path,required=True);p.add_argument('--output',type=Path,required=True);p.add_argument('--state-dir',type=Path,required=True);a=p.parse_args();main(a.lane_root,a.reference_root,a.output,a.state_dir)
