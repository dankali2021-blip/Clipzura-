import Foundation
import AppKit
import SceneKit
import Metal
import simd

// Original procedural town and characters. No Roblox assets or network calls.
let args = CommandLine.arguments
guard args.count >= 4 else { fatalError("config.json output.mp4 ffmpeg") }
let config = try JSONSerialization.jsonObject(with: Data(contentsOf: URL(fileURLWithPath: args[1]))) as! [String: Any]
let width = config["width"] as? Int ?? 1080
let height = config["height"] as? Int ?? 1920
let fps = config["fps"] as? Int ?? 24
let durations = config["durations"] as? [Double] ?? [3, 3, 3, 3]
let duration = durations.reduce(0, +)
let dusk = config["theme"] as? String == "dusk"
let detailed = config["avatar_style"] as? String == "streetwear"
func color(_ hex: Int) -> NSColor {
    NSColor(red: CGFloat((hex >> 16) & 255)/255, green: CGFloat((hex >> 8) & 255)/255, blue: CGFloat(hex & 255)/255, alpha: 1)
}
let scene = SCNScene()
scene.background.contents = color(dusk ? 0x383957 : 0x6BB7F4)
scene.fogColor = color(dusk ? 0x51536D : 0x6BB7F4)
scene.fogStartDistance = 24; scene.fogEndDistance = 65
func material(_ hex: Int) -> SCNMaterial {
    let m = SCNMaterial(); m.diffuse.contents = color(hex)
    m.lightingModel = .physicallyBased; m.roughness.contents = 0.78; m.metalness.contents = 0.0
    return m
}
@discardableResult func box(_ size: SCNVector3, _ pos: SCNVector3, _ hex: Int, _ parent: SCNNode? = nil, bevel: CGFloat = 0.025) -> SCNNode {
    let geometry = SCNBox(width: CGFloat(size.x), height: CGFloat(size.y), length: CGFloat(size.z), chamferRadius: bevel)
    geometry.materials = [material(hex)]
    let n = SCNNode(geometry: geometry); n.position = pos; n.castsShadow = true
    (parent ?? scene.rootNode).addChildNode(n); return n
}
func text(_ label: String, _ pos: SCNVector3, _ size: CGFloat, _ hex: Int, _ parent: SCNNode? = nil) {
    let g = SCNText(string: label, extrusionDepth: 0.005)
    g.font = NSFont.systemFont(ofSize: 1, weight: .heavy); g.flatness = 0.2; g.materials = [material(hex)]
    let n = SCNNode(geometry: g); let bounds = n.boundingBox
    n.pivot = SCNMatrix4MakeTranslation((bounds.max.x-bounds.min.x)/2, 0, 0)
    n.scale = SCNVector3(size,size,size); n.position = pos; (parent ?? scene.rootNode).addChildNode(n)
}
box(SCNVector3(256,0.4,256), SCNVector3(0,-0.3,-30), 0x66AB4B)
box(SCNVector3(7,0.05,120), SCNVector3(0,-0.05,-30), 0x454B55)
for side: Float in [-1,1] {
    box(SCNVector3(2,0.13,120), SCNVector3(side*4.5,0,-30), 0xE4DAC6)
    for i in 0..<28 {
        box(SCNVector3(0.13,0.02,1.3), SCNVector3(side*0.12,0.0,Float(i)*3-18), 0xF4DC99)
    }
}
for i in 0..<7 { box(SCNVector3(5.6,0.02,0.28), SCNVector3(0,0.02,Float(i)*0.55-1.5), 0xF2E8D4) }
let houseColors = [0xDF9677,0x72B7AB,0xF3CF75,0x93B3D9,0xDF9CAF,0x86C3DC]
for side: Float in [-1,1] {
    for i in 0..<9 {
        let x = side*8; let z = Float(i) * -7 + 2
        let h: Float = i%2 == 0 ? 6.0 : 7.5
        box(SCNVector3(5.0,h,4.5),SCNVector3(x,h/2,z),houseColors[(i+(side<0 ? 0:2))%houseColors.count],bevel:0.08)
        box(SCNVector3(5.45,0.2,4.95),SCNVector3(x,h+0.05,z),0xF4F0DF)
        let roofGeo=SCNPyramid(width:5.6,height:1.8,length:5.2);roofGeo.materials=[material(0x415472)]
        let roof=SCNNode(geometry:roofGeo);roof.position=SCNVector3(x,h+0.95,z);roof.castsShadow=true;scene.rootNode.addChildNode(roof)
        for row in 0..<Int(h*3) {
            box(SCNVector3(5.01,0.025,0.018),SCNVector3(x,Float(row)/3+0.15,z+2.26),0xFFFFFF,bevel:0)
        }
        for wx:Float in [-1.55,1.55] {
            for wy:Float in [1.7,h-1.3] {
                box(SCNVector3(1.25,1.4,0.14),SCNVector3(x+wx,wy,z+2.32),0xF7F5E9)
                box(SCNVector3(1.0,1.15,0.16),SCNVector3(x+wx,wy,z+2.34),0x6A9BB3)
                box(SCNVector3(0.06,1.15,0.19),SCNVector3(x+wx,wy,z+2.36),0xF7F5E9)
                box(SCNVector3(1.0,0.06,0.19),SCNVector3(x+wx,wy,z+2.36),0xF7F5E9)
            }
        }
        box(SCNVector3(1.8,0.18,1.0),SCNVector3(x,0.1,z+2.7),0xCFCDBF)
        for rail:Float in [0.45,1.05] {box(SCNVector3(0.1,0.12,5.8),SCNVector3(side*5.4,rail,z),0xF8F5E7)}
        for picket in 0..<10 {box(SCNVector3(0.14,1.35,0.13),SCNVector3(side*5.4,0.7,z-2.7+Float(picket)*0.6),0xF8F5E7)}
        box(SCNVector3(1.05,2.1,0.1),SCNVector3(x,1.05,z+2.3),0x6D6669)
        for wx: Float in [-1.55,1.55] {
            box(SCNVector3(0.95,1.15,0.13),SCNVector3(x+wx,h-1.3,z+2.3),0xF9E8AF)
            box(SCNVector3(1.12,0.09,0.22),SCNVector3(x+wx,h-1.9,z+2.35),0xF6EBDC)
        }
        if i == 0 { text(side<0 ? "POST" : "HOME",SCNVector3(x,h-0.35,z+2.37),0.36,0xFFFFFF) }
        let tx = side*5.8
        box(SCNVector3(0.3,1.7,0.3),SCNVector3(tx,0.8,z-2.6),0x8B6952)
        for crown in 0..<3 {
            let geo=SCNSphere(radius:0.85);geo.segmentCount=10;geo.materials=[material(crown%2==0 ? 0x3C873B:0x559B40)]
            let node=SCNNode(geometry:geo);node.position=SCNVector3(tx+Float(crown-1)*0.45,2.4+Float(crown%2)*0.5,z-2.6)
            node.castsShadow=true;scene.rootNode.addChildNode(node)
        }
    }
}
for x: Float in [-4.0,4.0] {
    box(SCNVector3(0.15,4.8,0.15),SCNVector3(x,2.4,-6),0x4F5B68)
    box(SCNVector3(0.8,0.24,0.65),SCNVector3(x,4.8,-6),0xF8EAC5)
}
func faceTexture(_ expression: Int) -> NSImage {
    let image=NSImage(size:NSSize(width:320,height:320));image.lockFocus()
    NSGraphicsContext.current?.imageInterpolation = .high
    let ink=color(0x24212A)
    func stroke(_ points:[NSPoint],_ width:CGFloat=6) {
        let path=NSBezierPath();path.move(to:points[0])
        if points.count==4 {path.curve(to:points[3],controlPoint1:points[1],controlPoint2:points[2])}
        else {for point in points.dropFirst(){path.line(to:point)}}
        ink.setStroke();path.lineWidth=width;path.lineCapStyle = .round;path.stroke()
    }
    for cx:CGFloat in [98,222] {
        if expression==4 {stroke([NSPoint(x:cx-30,y:188),NSPoint(x:cx+30,y:188)]);continue}
        if !detailed {
            ink.setFill();NSBezierPath(ovalIn:NSRect(x:cx-14,y:165,width:28,height:47)).fill()
            NSColor.white.withAlphaComponent(0.8).setFill();NSBezierPath(ovalIn:NSRect(x:cx-7,y:192,width:6,height:9)).fill()
            continue
        }
        let eye=NSBezierPath(ovalIn:NSRect(x:cx-35,y:155,width:70,height:61))
        NSColor.white.setFill();eye.fill();ink.setStroke();eye.lineWidth=5;eye.stroke()
        let pupil=NSBezierPath(ovalIn:NSRect(x:cx-8,y:164,width:23,height:40));ink.setFill();pupil.fill()
        NSColor.white.setFill();NSBezierPath(ovalIn:NSRect(x:cx+1,y:189,width:8,height:9)).fill()
        let raised:CGFloat=expression==2 ? 22:expression==1 && cx<160 ? 15:0
        stroke([NSPoint(x:cx-35,y:238+raised),NSPoint(x:cx-9,y:250+raised),NSPoint(x:cx+8,y:248+raised),NSPoint(x:cx+35,y:239+raised)],7)
    }
    if expression==2 {
        ink.setFill();NSBezierPath(ovalIn:NSRect(x:139,y:60,width:44,height:61)).fill()
        color(0xC78787).setFill();NSBezierPath(ovalIn:NSRect(x:150,y:62,width:24,height:12)).fill()
    } else {
        stroke([NSPoint(x:102,y:112),NSPoint(x:141,y:76),NSPoint(x:201,y:80),NSPoint(x:230,y:118)],7)
        if expression==3 {
            let smile=NSBezierPath();smile.move(to:NSPoint(x:102,y:112));smile.curve(to:NSPoint(x:230,y:118),controlPoint1:NSPoint(x:140,y:65),controlPoint2:NSPoint(x:204,y:73));smile.close()
            NSColor.white.setFill();smile.fill();ink.setStroke();smile.lineWidth=6;smile.stroke()
        }
    }
    image.unlockFocus();return image
}
let expressions=(0...4).map{faceTexture($0)}
func paintingTexture() -> NSImage {
    let image=NSImage(size:NSSize(width:512,height:400));image.lockFocus()
    color(0xFFF2D8).setFill();NSBezierPath(rect:NSRect(x:0,y:0,width:512,height:400)).fill()
    for (i,hex) in [0xD95A6A,0x80B98B,0x7B81C5,0xE5B95F].enumerated() {
        let line=NSBezierPath();line.move(to:NSPoint(x:30+i*25,y:80+i*65))
        line.curve(to:NSPoint(x:460-i*19,y:70+i*60),controlPoint1:NSPoint(x:130,y:360-i*20),controlPoint2:NSPoint(x:380,y:10+i*35))
        color(hex).setStroke();line.lineWidth=22;line.stroke()
    }
    image.unlockFocus();return image
}
func clothingTexture(_ shirt:Int, _ pants:Bool=false) -> NSImage {
    let img=NSImage(size:NSSize(width:512,height:512));img.lockFocus()
    color(pants ? 0x333B4B:shirt).setFill();NSBezierPath(rect:NSRect(x:0,y:0,width:512,height:512)).fill()
    for row in 0..<180 {
        NSColor(white:row%2==0 ? 0.95:0.15,alpha:0.035).setStroke()
        let line=NSBezierPath();let y=CGFloat(row)*3;line.move(to:NSPoint(x:0,y:y));line.line(to:NSPoint(x:512,y:y));line.lineWidth=1;line.stroke()
    }
    if !pants {
        color(0xE9EBE2).withAlphaComponent(0.8).setStroke()
        let seam=NSBezierPath();seam.move(to:NSPoint(x:246,y:510));seam.line(to:NSPoint(x:255,y:60));seam.lineWidth=3;seam.stroke()
        let pocket=NSBezierPath(roundedRect:NSRect(x:90,y:60,width:332,height:135),xRadius:25,yRadius:25)
        color(shirt).blended(withFraction:0.25,of:NSColor.black)!.setStroke();pocket.lineWidth=5;pocket.stroke()
        for x:CGFloat in [205,300] {
            let cord=NSBezierPath();cord.move(to:NSPoint(x:x,y:490));cord.line(to:NSPoint(x:x-7,y:342));NSColor.white.setStroke();cord.lineWidth=7;cord.stroke()
        }
    } else {
        for y:CGFloat in [150,190] {
            let rip=NSBezierPath();rip.move(to:NSPoint(x:70,y:y));rip.line(to:NSPoint(x:440,y:y+15));color(0x9DA2AA).setStroke();rip.lineWidth=9;rip.stroke()
        }
        let seam=NSBezierPath();seam.move(to:NSPoint(x:35,y:0));seam.line(to:NSPoint(x:35,y:512));color(0xA4A9AE).setStroke();seam.lineWidth=3;seam.stroke()
    }
    img.unlockFocus();return img
}
// Rounded, tapered hair locks follow a 3D curve, rather than flat extrusions.
func hairLock(_ points:[SIMD3<Float>], _ radius:Float, _ shade:Int) -> SCNNode {
    var vertices:[SCNVector3]=[], normals:[SCNVector3]=[], indices:[Int32]=[]
    let rings=14,sides=10
    for i in 0...rings {
        let t=Float(i)/Float(rings),u=1-t
        let c0:Float=u*u*u,c1:Float=3*u*u*t,c2:Float=3*u*t*t,c3:Float=t*t*t
        let first:SIMD3<Float>=points[0]*c0+points[1]*c1
        let last:SIMD3<Float>=points[2]*c2+points[3]*c3
        let center:SIMD3<Float>=first+last
        let d0:SIMD3<Float>=(points[1]-points[0])*(3*u*u)
        let d1:SIMD3<Float>=(points[2]-points[1])*(6*u*t)
        let d2:SIMD3<Float>=(points[3]-points[2])*(3*t*t)
        let tangent:SIMD3<Float>=simd_normalize(d0+d1+d2)
        let axis=abs(tangent.y)>0.9 ? SIMD3<Float>(1,0,0):SIMD3<Float>(0,1,0)
        let right=simd_normalize(simd_cross(tangent,axis)),up=simd_cross(right,tangent)
        let r=radius*pow(1-t,0.65)+0.003
        for side in 0...sides {
            let angle=Float(side)*2*Float.pi/Float(sides)
            let rx:SIMD3<Float>=right*cos(angle),uy:SIMD3<Float>=up*sin(angle)
            let normal:SIMD3<Float>=rx+uy
            let point:SIMD3<Float>=center+normal*r
            vertices.append(SCNVector3(point.x,point.y,point.z));normals.append(SCNVector3(normal.x,normal.y,normal.z))
        }
    }
    for ring in 0..<rings {for side in 0..<sides {
        let a=Int32(ring*(sides+1)+side),b=a+Int32(sides+1)
        indices += [a,b,a+1,a+1,b,b+1]
    }}
    let geometry=SCNGeometry(sources:[SCNGeometrySource(vertices:vertices),SCNGeometrySource(normals:normals)],elements:[SCNGeometryElement(indices:indices,primitiveType:.triangles)])
    let m=material(shade);m.roughness.contents=0.62;geometry.materials=[m]
    let node=SCNNode(geometry:geometry);node.castsShadow=true;return node
}
func faceGeometry() -> SCNGeometry {
    var vertices:[SCNVector3]=[],uv:[CGPoint]=[],indices:[Int32]=[]
    for i in 0...32 {
        let t=Float(i)/32,angle=(t-0.5)*1.85
        for y:Float in [-0.49,0.49] {
            vertices.append(SCNVector3(sin(angle)*0.537,y,cos(angle)*0.537))
            uv.append(CGPoint(x:CGFloat(t),y:y<0 ? 0:1))
        }
    }
    for i in 0..<32 {let a=Int32(i*2);indices += [a,a+2,a+1,a+1,a+2,a+3]}
    return SCNGeometry(sources:[SCNGeometrySource(vertices:vertices),SCNGeometrySource(textureCoordinates:uv)],elements:[SCNGeometryElement(indices:indices,primitiveType:.triangles)])
}
struct Person { let root: SCNNode; let left: SCNNode; let right: SCNNode; let legL: SCNNode; let legR: SCNNode; let face:SCNNode; let hair:[SCNNode] }
func person(_ shirt: Int, _ hair: Int, _ sister:Bool=false) -> Person {
    let root=SCNNode();scene.rootNode.addChildNode(root)
    let torso=box(SCNVector3(1.7,1.8,1.0),SCNVector3(0,2.8,0),shirt,root,bevel:0.075)
    if detailed {torso.geometry!.firstMaterial!.diffuse.contents=clothingTexture(shirt)}
    box(SCNVector3(1.68,0.16,1.02),SCNVector3(0,1.98,0),detailed ? 0x272D3A:shirt,root,bevel:0.05)
    if detailed {box(SCNVector3(1.25,0.32,1.13),SCNVector3(0,3.55,-0.12),shirt,root,bevel:0.14)}
    let headGeo=SCNCylinder(radius:0.53,height:0.96);headGeo.radialSegmentCount=48;headGeo.materials=[material(0xEBC292)]
    let head=SCNNode(geometry:headGeo);head.position=SCNVector3(0,4.2,0);root.addChildNode(head)
    let decal=faceGeometry();let fm=SCNMaterial();fm.diffuse.contents=expressions[1];fm.lightingModel = .constant;fm.isDoubleSided=false;decal.materials=[fm]
    let face=SCNNode(geometry:decal);face.position=SCNVector3(0,4.2,0);root.addChildNode(face)
    var hairParts:[SCNNode]=[]
    let cap=SCNSphere(radius:0.59);cap.segmentCount=36;cap.materials=[material(hair)]
    let capNode=SCNNode(geometry:cap);capNode.scale=SCNVector3(1,0.43,1.02);capNode.position=SCNVector3(0,4.7,-0.02);root.addChildNode(capNode);hairParts.append(capNode)
    for i in 0..<(detailed ? 18:7) {
        let x=Float(i%6)/5*0.9-0.45,z=Float(i/6)*(-0.22)
        let tip=detailed ? SIMD3<Float>(x+0.12,4.5+Float(i%3)*0.06,0.54):SIMD3<Float>(x+0.32,5.08+Float(i%3)*0.08,z+0.14)
        let points=[SIMD3<Float>(x-0.12,4.68,z-0.18),SIMD3<Float>(x-0.19,5.15,z-0.12),SIMD3<Float>(x+0.08,5.13,0.37+z),tip]
        let n=hairLock(points,detailed ? 0.1:0.18,hair);root.addChildNode(n);hairParts.append(n)
    }
    if sister {
        for side:Float in [-1,1] {
            let pony=box(SCNVector3(0.45,1.5,0.65),SCNVector3(side*0.63,4.05,-0.2),hair,root,bevel:0.2);hairParts.append(pony)
            box(SCNVector3(0.47,0.13,0.67),SCNVector3(side*0.63,4.51,-0.2),0xF5BE64,root,bevel:0.04)
        }
    } else if !detailed {
        let band=SCNCylinder(radius:0.545,height:0.17);band.radialSegmentCount=48;band.materials=[material(0x235CAA)]
        let n=SCNNode(geometry:band);n.position=SCNVector3(0,4.57,0);root.addChildNode(n)
    }
    var arms: [SCNNode]=[];var legs: [SCNNode]=[]
    for side: Float in [-1,1] {
        let a=SCNNode();a.position=SCNVector3(side*1.28,3.5,0);root.addChildNode(a)
        box(SCNVector3(0.75,1.1,0.94),SCNVector3(0,-0.42,0),shirt,a,bevel:0.04)
        box(SCNVector3(0.75,0.65,0.94),SCNVector3(0,-1.3,0),0xEBC292,a,bevel:0.04)
        if detailed {box(SCNVector3(0.78,0.42,0.97),SCNVector3(0,-1.06,0),shirt,a,bevel:0.05)}
        arms.append(a)
        let l=SCNNode();l.position=SCNVector3(side*0.43,1.9,0);root.addChildNode(l)
        let trouser=box(SCNVector3(0.78,1.65,0.9),SCNVector3(0,-0.8,0),detailed ? 0x333B4B:0x234D8D,l,bevel:0.04)
        if detailed {trouser.geometry!.firstMaterial!.diffuse.contents=clothingTexture(shirt,true)}
        box(SCNVector3(0.82,0.28,1.1),SCNVector3(0,-1.76,0.1),0xF4EEE4,l,bevel:0.04);legs.append(l)
    }
    return Person(root:root,left:arms[0],right:arms[1],legL:legs[0],legR:legs[1],face:face,hair:hairParts)
}
let hero=person(detailed ? 0x727C89:0x2B66C0,0x24212B), friend=person(0xD88965,0x342B34,true)
friend.root.position=SCNVector3(2.4,0,3.8)
let parcel=box(SCNVector3(0.7,0.55,0.6),SCNVector3(0,2.6,0.9),0xA17AD5,hero.root)
box(SCNVector3(0.12,0.56,0.61),SCNVector3(0,0,0),0xF5E8BC,parcel,bevel:0)
let painting=box(SCNVector3(1.65,1.25,0.12),SCNVector3(0,2.7,1.0),0xB3895D,friend.root)
let canvas=SCNNode(geometry:SCNPlane(width:1.5,height:1.1));canvas.geometry!.firstMaterial!.diffuse.contents=paintingTexture();canvas.position=SCNVector3(0,0,0.07);painting.addChildNode(canvas)
let miniature=SCNNode();miniature.position=SCNVector3(0.5,2.6,1.2);scene.rootNode.addChildNode(miniature)
box(SCNVector3(1.6,0.12,0.8),SCNVector3(0,0,0),0x8BAE83,miniature)
for x: Float in [-0.45,0.45] {
    box(SCNVector3(0.38,0.42,0.45),SCNVector3(x,0.26,0),x<0 ? 0xB09AD5:0xE9C890,miniature)
    box(SCNVector3(0.45,0.08,0.51),SCNVector3(x,0.51,0),0x5C657A,miniature)
}
let ambient=SCNNode();ambient.light=SCNLight();ambient.light!.type = .ambient
ambient.light!.color=color(dusk ? 0xB7B9E9:0xE2E6EB);ambient.light!.intensity=480;scene.rootNode.addChildNode(ambient)
let sun=SCNNode();sun.light=SCNLight();sun.light!.type = .directional;sun.light!.intensity=dusk ? 850:1650
sun.light!.color=color(0xFFE3BE);sun.light!.castsShadow=true;sun.light!.shadowMode = .deferred
sun.light!.shadowRadius=5;sun.light!.shadowSampleCount=16;sun.light!.shadowMapSize=CGSize(width:2048,height:2048)
sun.light!.shadowColor=NSColor(white:0,alpha:0.25);sun.eulerAngles=SCNVector3(-0.8,-0.7,0);scene.rootNode.addChildNode(sun)
let camera=SCNNode();camera.camera=SCNCamera();camera.camera!.fieldOfView=46;camera.camera!.zFar=100
camera.camera!.wantsHDR=true;camera.camera!.exposureOffset=0.15
camera.camera!.screenSpaceAmbientOcclusionIntensity=0.7
camera.camera!.screenSpaceAmbientOcclusionRadius=0.4
scene.rootNode.addChildNode(camera)
guard let device=MTLCreateSystemDefaultDevice() else { fatalError("Metal renderer unavailable") }
let renderer=SCNRenderer(device:device,options:nil);renderer.scene=scene;renderer.pointOfView=camera
let task=Process();task.executableURL=URL(fileURLWithPath:args[3])
task.arguments=["-y","-hide_banner","-loglevel","error","-f","rawvideo","-pixel_format","rgba","-video_size","\(width)x\(height)","-framerate","\(fps)","-i","-","-an","-c:v","libx264","-preset","fast","-crf","18","-pix_fmt","yuv420p","-movflags","+faststart",args[2]]
let pipe=Pipe();task.standardInput=pipe;task.standardOutput=FileHandle.standardError;try task.run()
func animate(_ time:Double) {
        var beat=0,offset=0.0
        while beat<durations.count-1 && time>=offset+durations[beat] { offset+=durations[beat];beat+=1 }
        let p=Float(min(1,(time-offset)/durations[beat]))
        func smooth(_ value:Float) -> Float {let v=max(0,min(1,value));return v*v*(3-2*v)}
        // The avatar travels through the town. Gait phase follows distance covered.
        var x:Float = -1.4,z:Float = -9,distance:Float=0,walking:Float=1
        if beat==0 {z = -9+9.2*p;distance=9.2*p}
        else if beat==1 {z=0.2+2.2*p;distance=9.2+2.2*p}
        else if beat==2 {
            let q=smooth(p/0.35);x = -1.4+0.3*q;z=2.4+0.9*q;distance=11.4+0.95*q
            walking=1-smooth((p-0.22)/0.13)
        } else {
            let q=smooth((p-0.28)/0.24);x = -1.1-0.4*q;z=3.3-0.75*q;distance=12.35+0.85*q
            walking=smooth((p-0.28)/0.06)*(1-smooth((p-0.46)/0.06))
        }
        let phase=distance*2.0,swing=sin(phase)*0.5*walking*(beat>=3 ? -1:1),bob=abs(sin(phase*2))*0.055*walking
        hero.root.position=SCNVector3(x,bob,z)
        hero.root.eulerAngles.y=beat<2 ? 0:beat==2 ? CGFloat(smooth(p/0.45)*0.75):CGFloat(0.75*(1-smooth(p/0.3)))
        hero.legL.eulerAngles.x=CGFloat(swing);hero.legR.eulerAngles.x=CGFloat(-swing)
        let hipBase:Float=1.9-bob-1.76*(1-cos(swing))
        let leftLift:Float=max(0,-sin(phase))*0.2*walking
        let rightLift:Float=max(0,sin(phase))*0.2*walking
        hero.legL.position.y=CGFloat(hipBase+leftLift)
        hero.legR.position.y=CGFloat(hipBase+rightLift)
        hero.left.eulerAngles.x=CGFloat(-swing*0.9);hero.right.eulerAngles.x=CGFloat(swing*0.9)
        hero.left.eulerAngles.z=0;hero.right.eulerAngles.z=0
        if beat==1 {hero.right.eulerAngles.x = -2.35;hero.right.eulerAngles.z=0.22}
        if beat>=2 {
            let surprise=beat>=3 ? smooth(p/0.3):0
            hero.left.eulerAngles.z=CGFloat(-surprise*0.6);hero.right.eulerAngles.z=CGFloat(surprise*0.6)
            hero.left.eulerAngles.x=CGFloat(-surprise*0.35);hero.right.eulerAngles.x=CGFloat(-surprise*0.35)
        }
        friend.root.eulerAngles.y = -0.45
        friend.left.eulerAngles.x=beat>=2 ? -0.8:0
        friend.right.eulerAngles.x=beat>=2 ? -0.8:0
        friend.left.eulerAngles.z=beat>=2 ? 0.35:0
        friend.right.eulerAngles.z=beat>=2 ? -0.35:0
        friend.root.position.y=beat>=3 ? CGFloat(abs(sin(p*Float.pi*3))*0.08):0
        let hairStory=(config["template"] as? String ?? "")=="truth_hair"
        parcel.isHidden=beat>=3 || hairStory
        painting.isHidden = !hairStory || beat<2
        friend.root.isHidden=beat<2
        let expression=hairStory && beat>=3 ? 2:beat==2 && p>0.62 ? 3:beat==2 ? 2:1
        hero.face.geometry!.firstMaterial!.diffuse.contents=expressions[(Int(time*10)%47==46) ? 4:expression]
        friend.face.geometry!.firstMaterial!.diffuse.contents=expressions[beat>=3 ? 3:0]
        let rainbow=[0xE94D69,0xEBA22A,0xEBC94D,0x4CAB72,0x487FDE,0x945BC9]
        for (i,h) in hero.hair.enumerated(){h.geometry!.firstMaterial!.diffuse.contents=color(hairStory && beat>=3 && p>0.28 ? rainbow[i%rainbow.count]:0x24212B)}
        miniature.isHidden=beat<3 || (config["template"] as? String ?? "parcel") != "parcel"
        miniature.position=SCNVector3(0.5,2.6,3.8)
        var target=SCNVector3(x,2.65,z)
        switch beat%4 {
        case 0:camera.position=SCNVector3(3.4,4.4,10.3-p*0.5)
        case 1:camera.position=SCNVector3(x-2.1,4.3,z+7.4)
        case 2:
            camera.position=SCNVector3(2.5,4.6,17.4-p*0.5);target=SCNVector3(0.5,2.7,3.5)
        default:
            camera.position=SCNVector3(1.8-p*0.7,4.5,17.2-p*0.4);target=SCNVector3(0.4,2.7,3.4)
        }
        camera.look(at:target)
}
let frames=Int(ceil(duration*Double(fps)))
for frame in 0..<frames {
    try autoreleasepool {
        let time=Double(frame)/Double(fps)
        animate(time)
        let image=renderer.snapshot(atTime:time,with:CGSize(width:width,height:height),antialiasingMode:.multisampling4X)
        var rect=CGRect(x:0,y:0,width:width,height:height)
        guard let cg=image.cgImage(forProposedRect:&rect,context:nil,hints:nil) else { fatalError("Frame rendering failed") }
        var bytes=[UInt8](repeating:0,count:width*height*4)
        bytes.withUnsafeMutableBytes { raw in
            let ctx=CGContext(data:raw.baseAddress,width:width,height:height,bitsPerComponent:8,bytesPerRow:width*4,space:CGColorSpaceCreateDeviceRGB(),bitmapInfo:CGImageAlphaInfo.premultipliedLast.rawValue)!
            ctx.draw(cg,in:rect)
        }
        if frame==Int(min(2.2,duration*0.2)*Double(fps)),let poster=config["poster"] as? String {
            let rep=NSBitmapImageRep(cgImage:cg)
            try rep.representation(using:.jpeg,properties:[.compressionFactor:0.9])!.write(to:URL(fileURLWithPath:poster))
        }
        try pipe.fileHandleForWriting.write(contentsOf:Data(bytes))
    }
}
try pipe.fileHandleForWriting.close();task.waitUntilExit()
if task.terminationStatus != 0 { exit(task.terminationStatus) }
