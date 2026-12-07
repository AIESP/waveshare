#!/usr/bin/env python3
# Source classification and candidate encoding only. No network/CAD export/app build/runtime.
import argparse, collections, copy, gzip, hashlib, io, json, math, re, shutil, struct, zipfile
from pathlib import Path

def sha(data):return hashlib.sha256(data).hexdigest()
def encoded(value):return (json.dumps(value,ensure_ascii=False,indent=2)+'\n').encode()
def make(reference,lane,state,output,write):
    prior=lane/'docs/platform/evidence/ports-waveshare-20261201/followups/p4module35057-native-source-round20b-20261205'
    owners=json.loads((prior/'native281-source-inspection.json').read_text())['sourceOwners'];sources={}
    for row in owners:
        data=(reference/row['ownerPath']).read_bytes();assert len(data)==row['bytes'] and sha(data)==row['sha256'];sources[row['logicalPath'].rsplit('/',1)[1]]=data
    model=json.loads(sources['model.json']);raw=gzip.decompress(sources['geometry.bin.gz']);step=gzip.decompress(sources['manufacturer-cad.stp.gz']);assert sha(step)=='3f8030a184d6774921506c5808316c7507fcd800f72493e838828a2f836520ac'
    ent={int(i):v.strip() for i,v in re.findall(r'#(\d+)\s*=\s*(.*?);',step.decode('ascii'),re.S)}
    def refs(i):return [int(x) for x in re.findall(r'#(\d+)',ent[i])]
    def xyz(i):return [float(v) for v in re.search(r',\s*\(([^()]*)\)\s*\)',ent[i])[1].split(',')]
    def descend(i):
        seen=set();todo=[i]
        while todo:
            j=todo.pop()
            if j not in seen:seen.add(j);todo+=refs(j)
        return seen
    for before,after,expected in [(33850,33869,[0,0,-.7984236]),(33874,71450,[0,0,0])]:
        aa,bb=refs(before),refs(after);assert xyz(aa[0])==[0,0,0] and xyz(bb[0])==expected and xyz(aa[1])==xyz(bb[1])==[0,0,1] and xyz(aa[2])==xyz(bb[2])==[1,0,0]
    dxflocator='docs/platform/evidence/ports-waveshare-20261201/followups/p4module28101-20261205/payload/web/platform/assets/waveshare-p4-module-no-ipex-mechanical/sku28101-current-land-pattern.zip'
    zipdata=(lane/dxflocator).read_bytes();assert sha(zipdata)=='dd071245e4c0392285ad7ee869b2c3ca06624704d5033f4b1fce07db98c4fcde'
    with zipfile.ZipFile(io.BytesIO(zipdata)) as z:dxf=z.read('ESP32-P4_Module-PCB-Land-Pattern.dxf')
    assert sha(dxf)=='cc4fba859c92354265ba04a830e8e3f1016f4b240ce9db356b625b144ecb4806'
    lines=dxf.decode().splitlines();pairs=[(int(lines[i].strip()),lines[i+1].strip()) for i in range(0,len(lines)-1,2)];records=[];record=[];section=''
    for k,v in pairs:
        if k==0:
            if record:records.append((section,record))
            record=[(k,v)]
        else:
            record.append((k,v))
            if record[0][1]=='SECTION' and k==2:section=v
    layers=collections.defaultdict(list)
    for sec,record in records:
        item=dict(record)
        if sec=='BLOCKS' and record[0][1]=='SOLID' and item.get(8) in ['TopLayer','TopPaste','TopSolder']:
            points=[[float(item[k]),float(item[k+10])] for k in [10,11,12,13]]
            layers[item[8]].append({'handle':item[5],'centerMm':[sum(p[k] for p in points)/4 for k in range(2)],'carrierFootprintSizeMm':[max(p[k] for p in points)-min(p[k] for p in points) for k in range(2)]})
    assert all(len(layers[k])==88 for k in ['TopLayer','TopPaste','TopSolder'])
    pads=layers['TopLayer'];groups={k:[] for k in ['left','bottom','right','top']}
    for pad in pads:
        x,y=pad['centerMm'];side='left' if x < -12 else 'right' if x>12 else 'bottom' if y < -12 else 'top';pad['side']=side;groups[side].append(pad)
    starts={'left':1,'bottom':23,'right':45,'top':67}
    for side,rows in groups.items():
        assert len(rows)==22
        rows.sort(key=lambda p:(-p['centerMm'][1] if side=='left' else p['centerMm'][0] if side=='bottom' else p['centerMm'][1] if side=='right' else -p['centerMm'][0]))
        for i,row in enumerate(rows):row['pin']=starts[side]+i;row['sourceFaceIds']=[];row['sourceSegments']=[]
    pads.sort(key=lambda p:p['pin'])
    # Each original STEP BOARD vertical planar facet is compared directly to independently parsed DXF centers.
    face_rows=[];gold_faces={};rear_cylinders=[]
    board_faces=refs(refs(33832)[0]);assert len(board_faces)==806
    for face in board_faces:
        surface=refs(face)[-1];typ=ent[surface].split('(')[0];vertices=[xyz(refs(i)[0]) for i in descend(face) if ent[i].startswith('VERTEX_POINT')]
        points=[(v[0]-12.49996357,v[1]-12.49996357,v[2]-.7984236) for v in vertices]
        xy=sorted(set((round(v[0],8),round(v[1],8)) for v in points));zlevels=sorted(set(round(v[2],6) for v in points))
        row={'face':face,'surface':surface,'type':typ}
        if typ=='PLANE':
            axis=refs(surface)[0];normal=xyz(refs(axis)[1]);sense=ent[face].endswith('.T.)');row['orientedSourceNormal']=[v*(1 if sense else -1) for v in normal]
        if typ=='PLANE' and len(xy)==2 and len(zlevels)==2:
            middle=[sum(p[k] for p in xy)/2 for k in range(2)];pad=min(pads,key=lambda p:math.dist(p['centerMm'],middle));radii=[math.dist(p,pad['centerMm']) for p in xy]
            # Conservative geometric selection fixed before candidate writes: points on native half-hole arc near0.255mm.
            if all(.24<r<.27 for r in radii):
                pad['sourceFaceIds'].append(face);pad['sourceSegments'].append(xy);gold_faces[face]={'pin':pad['pin'],'side':pad['side'],'points':points,'normal':row['orientedSourceNormal']};row.update({'classification':'photo-supported plated castellation wall','pin':pad['pin'],'sourceVertexRadiiMm':radii})
            else:row['classification']='nativeBOARD bulk/outer surface; no conductor-top extent inferred'
        elif typ=='CYLINDRICAL_SURFACE':
            axis=refs(surface)[0];ars=refs(axis);rear_cylinders.append({'face':face,'surface':surface,'sourceAxisOriginMm':xyz(ars[0]),'radiusMm':float(ent[surface].rsplit(',',1)[1][:-1])});row['classification']='rear-slot curved wall preserved; plated finish/electrical function unconfirmed'
        else:row['classification']='nativeBOARD bulk plane; module top/bottom plating extents not encoded separately'
        face_rows.append(row)
    assert len(gold_faces)==704 and len(rear_cylinders)==4 and all(len(p['sourceFaceIds'])==8 for p in pads)
    # Distinguish the88 native arc centers and physical openings from the carrier pad rectangle.
    for pad in pads:
        xy=set(p for seg in pad['sourceSegments'] for p in seg);side=pad['side'];axis=0 if side in ['left','right'] else 1;other=1-axis;edge=min(p[axis] for p in xy) if side in ['left','bottom'] else max(p[axis] for p in xy);ends=[p for p in xy if abs(p[axis]-edge)<1e-6];assert len(ends)==2
        c=[0.,0.];c[axis]=edge;c[other]=sum(p[other] for p in ends)/2;pad['nativeArcCenterMm']=c;pad['dxfNativeCenterResidualMm']=math.dist(c,pad['centerMm']);assert pad['dxfNativeCenterResidualMm']<.001
        pad['openingAlongEdgeMm']=abs(ends[0][other]-ends[1][other]);pad['arcInboardDepthMm']=max(abs(p[axis]-edge) for p in xy);pad['nativeWallHeightMm']=.7999996;pad.pop('sourceSegments')
        for layer in ['TopPaste','TopSolder']:
            otherpad=min(layers[layer],key=lambda x:math.dist(x['centerMm'],pad['centerMm']));assert math.dist(otherpad['centerMm'],pad['centerMm'])<1e-8
    quant=lambda p:tuple(round(v*1e4) for v in p)
    incident=collections.defaultdict(set);fkeys={}
    for face,row in gold_faces.items():
        keys={quant(v) for v in row['points']};assert len(keys)==4;fkeys[face]=keys
        for key in keys:incident[key].add(face)
    pcb=model['parts'][0];assert pcb['name']=='pcb-main' and pcb['vertexCount']==9948
    blocks={'substrate':bytearray(),**{side:bytearray() for side in groups}};tri_to_face=collections.Counter();pin_tri=collections.Counter();source_pcb=raw[:pcb['vertexCount']*24]
    for offset in range(0,len(source_pcb),72):
        tri=source_pcb[offset:offset+72];values=list(struct.iter_unpack('<ffffff',tri));near=[]
        for value in values:
            key=quant(value[:3]);possible=set()
            for dx in [-1,0,1]:
                for dy in [-1,0,1]:
                    for dz in [-1,0,1]:possible.update(incident.get((key[0]+dx,key[1]+dy,key[2]+dz),set()))
            near.append(possible)
        common=set.intersection(*near)
        matches=[f for f in common if all(min(math.dist(value[:3],p) for p in gold_faces[f]['points'])<=2e-6 for value in values)]
        if matches:
            assert len(matches)==1;face=matches[0];row=gold_faces[face]
            for value in values:assert min(math.dist(value[:3],p) for p in row['points'])<=2e-6
            blocks[row['side']].extend(tri);tri_to_face[face]+=1;pin_tri[row['pin']]+=1
        else:blocks['substrate'].extend(tri)
    if not (set(tri_to_face)==set(gold_faces) and set(tri_to_face.values())=={2} and set(pin_tri)==set(range(1,89)) and set(pin_tri.values())=={16}):
        negative={'sourceFaces':len(gold_faces),'mappedSourceFaces':len(tri_to_face),'faceTriangleCounts':dict(collections.Counter(tri_to_face.values())),'pinTriangleCounts':dict(collections.Counter(pin_tri.values())),'mappedPins':len(pin_tri),'missingFaceIds':sorted(set(gold_faces)-set(tri_to_face))[:20],'candidateWritten':False};(state/'source-face-matching-negative.json').write_bytes(encoded(negative));print(json.dumps(negative));raise AssertionError('Sourceface-to-buffer mapping unresolved before largewrites')
    new_pcb=b''.join(blocks.values());assert len(new_pcb)==len(source_pcb)
    before=collections.Counter(source_pcb[i:i+72] for i in range(0,len(source_pcb),72));after=collections.Counter(new_pcb[i:i+72] for i in range(0,len(new_pcb),72));assert before==after
    afterraw=new_pcb+raw[len(source_pcb):];afterbin=gzip.compress(afterraw,compresslevel=9,mtime=0);assert afterraw[len(source_pcb):]==raw[len(source_pcb):]
    candidate=copy.deepcopy(model);candidate['id']='waveshare-p4-module-16mb-ipex-cpu-draft';candidate['binary']='geometry.bin.gz';candidate['binaryCompression']='gzip';parts=[];at=0
    for name,data in blocks.items():
        rows=list(struct.iter_unpack('<ffffff',data));part=copy.deepcopy(pcb);part.update({'name':'pcb-main' if name=='substrate' else 'pcb-solder-bank-'+name,'role':'pcb' if name=='substrate' else 'component','color':'#171819' if name=='substrate' else '#d8b55d','byteOffset':at,'vertexCount':len(rows),'boundsMm':[[min(v[k] for v in rows) for k in range(3)],[max(v[k] for v in rows) for k in range(3)]],'basis':'OriginalnativeBOARD triangles only, partitioned by independentDXF centers and704STEP half-hole wall facets. Black is photo-backed substrate approximation; gold is visible contact-wall approximation. Top/bottompadfinish remains unmodeled; no footprintrectangle fabricated.'});parts.append(part);at+=len(data)
    candidate['parts']=parts+copy.deepcopy(model['parts'][1:]);candidate['photoRegistration']={};candidate['limitations']+=['UNADOPTED SKU35057 CPUcandidate: independent88contact/704native-wall source partition only, substrate nearblack and plated half-hole walls gold. Motherboard landpattern does not define module flatpad plating; top/bottompadfinish, rear silver-feature material, exact color, photo registration and manufacturingfit remain unresolved.','NativeANT geometry/transform/material and all other native triangles preserved. CAD mouth+Z and cavitydepth are geometricdata only; no mating/electrical/protocol/guest acceptance and no connectionanchors. NoGPU/browser/server/app-build execution in this candidate stage.']
    candidate['sourceSearch']['sku35057CpuSourcePartition']={'evidence':'docs/platform/evidence/ports-waveshare-20261201/followups/p4module35057-cpu-candidate-round20c-20261205/source-recheck.json','sourceOriginalComponent':0,'wallFaces':704,'terminals':88,'newPhysicalGeometry':False,'newRuntimeAnchors':False}
    # Candidate model/plan refer to original sources by owner locator; no originalsource file is copied.
    candidate['artifacts']={'geometry.bin.gz':sha(afterbin)}
    candidate['provenance']['originalSourceExporter']={'generator':model['provenance']['generator'],'generatorSha256':model['provenance']['generatorSha256']}
    candidate['provenance']['generator']='docs/platform/evidence/ports-waveshare-20261201/followups/p4module35057-cpu-candidate-round20c-20261205/prepare-cpu-candidate.py'
    candidate['provenance']['generatorSha256']=sha(Path(__file__).read_bytes())
    candidate['provenance']['derivation']='Existingnative triangle partition/reorder only; DXF/STEP independently reread; no CAD export or new physical triangles.'
    candidate['sourceCoverage']['manufacturer-cad.stp.gz']['scope']='Allnative triangles retained once. Sourcecomponent0 is partitioned into5disjointdrawranges; repeatedsourceComponent0 metadata is not duplicategeometry.'
    modelbytes=encoded(candidate)
    plan={'schemaVersion':1,'targetId':'waveshare-esp32-p4-module-16mb-ipex','sku':'35057','candidateAsset':'waveshare-p4-module-16mb-ipex-cpu-draft','sourceOwnerReferences':owners,'rawCommonLandPattern':{'locator':dxflocator,'containerSha256':sha(zipdata),'member':'ESP32-P4_Module-PCB-Land-Pattern.dxf','memberSha256':sha(dxf),'scope':'carrierlandpattern positions only, never moduleplating extents'},'sourceTransformsUnchanged':model['sourceTransform'],'native0Partition':{'substrateVertexCount':len(blocks['substrate'])//24,'goldBankVertexCounts':{k:len(v)//24 for k,v in blocks.items() if k!='substrate'},'sourceFacesPerContact':8,'sourceIndicesPreserved':list(range(282))},'noNativeTrianglesAddedRemovedOrChanged':True,'nativeANTUnchanged':True,'wholeProductAccepted':False,'rootAdoptionRequired':True}
    planbytes=encoded(plan);rights=b'Waveshare manufacturer CAD and photographs retain original rights; public download grants no additional license. This candidate material partition does not relicense the source geometry.\n'
    payload={'model.json':modelbytes,'geometry.bin.gz':afterbin,'candidate-plan.json':planbytes,'SOURCE-RIGHTS.txt':rights}
    rowaudit=[]
    for pad in pads:
        rowaudit.append({**pad,'material':'#d8b55d on originalhalf-hole walls only','triangles':pin_tri[pad['pin']],'vertices':pin_tri[pad['pin']]*3,'carrier':'nativeBOARD/PCB_ASM assembly','electricalAndMating':'unverified'})
    audit={'sourceOwners':owners,'stepSha256':sha(step),'dxfContainerSha256':sha(zipdata),'dxfMemberSha256':sha(dxf),'dxfLayerPadCounts':{k:len(v) for k,v in layers.items()},'dxfIsCarrierFootprintNotModulePadOutline':True,'BOARDProduct':33856,'BOARDSolid':33832,'BOARDPlacementZMm':-.7984236,'PCBASMToRootIdentity':True,'boardFaceCount':806,'goldWallFaceCount':704,'goldTriangles':sum(pin_tri.values()),'goldVertices':sum(pin_tri.values())*3,'all88Have8Faces16Triangles':True,'sourceGeometryCoverage':{'originalDecodedBytes':len(raw),'candidateDecodedBytes':len(afterraw),'pcbTriangleMultisetExact':True,'nonPCBBytesExact':True,'originalNativeComponentCount':282,'omittedNativeComponents':0,'newPhysicalTriangles':0,'holesPreservedByteExactWithinTriangleMultiset':True},'rearSlotCurvedFaces':rear_cylinders,'contactRows':rowaudit,'sourceFaceClassifications':face_rows,'materialQualifications':['Nearblack#171819 is an uncalibrated appearance approximation supported by own16MB-U front and target-linked backphotos.','Gold#d8b55d applies only to704native half-hole wall faces; actualfinish/thickness and flat top/bottom copperpads are not encoded by thisCAD and remain missing.','No carrierland rectangle is added as modulecopper; no guessed pad area or hiddennet.','Rear2silverfeature semantics/material and all manufacturingfit/electrical/mating remain unknown.'],'noNetwork':True,'notGpuOrRuntimeAcceptance':True}
    output.mkdir(parents=True,exist_ok=True);(output/'source-recheck.json').write_bytes(encoded(audit))
    # Static source frames, not runtimeanchors or certified mating frames.
    normals={'left':[-1,0,0],'bottom':[0,-1,0],'right':[1,0,0],'top':[0,1,0]};frames=[]
    for side,rows in groups.items():
        center=[sum(p['nativeArcCenterMm'][k] for p in rows)/22 for k in range(2)]+[-.3999998]
        sourceNormals=[gold_faces[f]['normal'] for pad in rows for f in pad['sourceFaceIds']];summed=[sum(n[k] for n in sourceNormals) for k in range(3)];length=math.sqrt(sum(v*v for v in summed));unit=[v/length for v in summed];normalError=math.dist(unit,normals[side]);assert normalError<1e-6
        frames.append({'meanOrientedSTEPWallNormal':unit,'normalAxisResidual':normalError,'sourceGroup':side+'-solder-bank','candidatePart':'pcb-solder-bank-'+side,'carrier':'nativeBOARD/PCB_ASM','centerMm':center,'normal':normals[side],'tangent':[0,1,0] if side in ['left','right'] else [1,0,0],'meaning':'Bankedge/source arc-center line at native wall midheight; not a socketmouth or runtimeanchor.','pinRange':[min(p['pin'] for p in rows),max(p['pin'] for p in rows)]})
    ant=next(p for p in model['parts'] if p.get('sourceComponent')==281);ab=raw[ant['byteOffset']:ant['byteOffset']+ant['vertexCount']*24];assert ab==afterraw[ant['byteOffset']:ant['byteOffset']+ant['vertexCount']*24]
    frames.append({'sourceGroup':'ANT-IPEX','candidatePart':ant['name'],'carrier':'nativePCB solderedassembly','centerMm':[-8.99996357,8.99996357,1.3],'normal':[0,0,1],'tangent':[1,0,0],'meaning':'Analytic retainedCAD topannulus datum from prior35057native sourcecheck; not certified targetmating/runtimeanchor.','nativeBufferSha256':sha(ab),'nativeMaterialAndTransformUnchanged':True})
    for frame in frames:
        n,t=frame['normal'],frame['tangent'];frame['bitangent']=[n[1]*t[2]-n[2]*t[1],n[2]*t[0]-n[0]*t[2],n[0]*t[1]-n[1]*t[0]];assert abs(sum(n[i]*t[i] for i in range(3)))<1e-12
    rotations=[[[1,0,0],[0,1,0],[0,0,1]],[[0,0,1],[0,1,0],[-1,0,0]],[[0,-1,0],[1,0,0],[0,0,1]]];cases=[]
    for r in rotations:
        for inspection in [0,50,100,0]:
            # Existinginspection moves onlyshield; bank+ANT+PCB remain one fixedassembly.
            maxerror=0.
            for f in frames:
                point=f['centerMm'];world=[sum(r[i][j]*point[j] for j in range(3))+[3,-5,7][i] for i in range(3)];back=[sum(r[j][i]*(world[j]-[3,-5,7][j]) for j in range(3)) for i in range(3)];maxerror=max(maxerror,math.dist(point,back))
            assert maxerror<1e-12;cases.append({'rotationRows':r,'inspectionPercent':inspection,'maxRigidInverseResidualMm':maxerror})
    framedata={'sourceOnlyReadOnlyFrames':frames,'runtimeAnchorsCreated':False,'candidateAndSourceTransformUnchanged':True,'cpuAnalyticRigidCases':cases,'runtimeInspectionNotExecuted':True,'matingElectricalProtocolAccepted':False};(output/'source-frames-and-rigidity.json').write_bytes(encoded(framedata))
    payloadsize=sum(len(v) for v in payload.values());small=sum(p.stat().st_size for root in [output,state] for p in root.rglob('*') if p.is_file());archiveupper=math.ceil((payloadsize+sum(p.stat().st_size for p in output.rglob('*') if p.is_file())+65536)*1.02);stageupper=small+payloadsize+archiveupper+262144;priorbudget=json.loads((state/'budget-before.json').read_text());estimate={'stage':'in-memory actualcandidate encoding before writes','payloadFiles':{k:{'bytes':len(v),'sha256':sha(v)} for k,v in payload.items()},'exactPayloadBytes':payloadsize,'archiveUpperBytes':archiveupper,'sourceEvidenceArchiveStageConservativeUpperBytes':stageupper,'stageCapBytes':6291456,'newGitReserveBytes':2097152,'brandWithStageAndGitReserveUpperBytes':priorbudget['conservativeExistingBytes']+stageupper+2097152,'brandCapBytes':204472320,'newNetworkBodyBytes':0,'largeCandidateWritesStarted':False,'freeBytes':shutil.disk_usage(output).free};assert stageupper<=6291456 and estimate['brandWithStageAndGitReserveUpperBytes']<=204472320 and estimate['freeBytes']>=3221225472
    estimatefile=state/'encoding-estimate.json'
    if not write:estimatefile.write_bytes(encoded(estimate))
    else:
        expected=json.loads(estimatefile.read_text());assert expected['payloadFiles']==estimate['payloadFiles'];target=output/'payload/web/platform/assets/waveshare-p4-module-16mb-ipex-cpu-draft';assert not target.exists();target.mkdir(parents=True)
        for name,data in payload.items():(target/name).write_bytes(data)
        (state/'candidate-write-receipt.json').write_bytes(encoded({'payloadFiles':estimate['payloadFiles'],'exactPayloadBytes':payloadsize,'inMemoryEstimateHashMatchedBeforeEveryWrite':True,'newGeometryNotSourceCopy':sha(afterbin)!=sha(sources['geometry.bin.gz']),'sourceCadOrSourceGeometryCopied':False,'newNetworkBodyBytes':0,'largeCandidateWritesFinished':True,'rootAdoption':False}))
    print(json.dumps({'payloadBytes':payloadsize,'geometryBytes':len(afterbin),'geometrySha256':sha(afterbin),'candidateModelSha256':sha(modelbytes),'stageUpperBytes':stageupper,'brandUpperWithGitReserveBytes':estimate['brandWithStageAndGitReserveUpperBytes'],'remainingAtUpper':204472320-estimate['brandWithStageAndGitReserveUpperBytes'],'goldContacts':88,'goldWallFaces':704,'mode':'write' if write else 'estimate-only'}))

if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--reference-root',type=Path,required=True);parser.add_argument('--lane-root',type=Path,required=True);parser.add_argument('--state-dir',type=Path,required=True);parser.add_argument('--output',type=Path,required=True);parser.add_argument('--write-candidate',action='store_true');args=parser.parse_args();make(args.reference_root,args.lane_root,args.state_dir,args.output,args.write_candidate)
